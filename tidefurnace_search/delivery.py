"""接收厂家持续交付的 XML 通告批次，逐批签发回执并按回执范围检索。"""

from dataclasses import dataclass, field
from datetime import date
import re
from xml.parsers import expat
from xml.parsers.expat import errors as expat_errors

from .documents import Notice
from .fleet import BulletinArchive, BulletinRevision, Firmware

NAMESPACE = 'urn:tidefurnace:delivery:1'
BATCH_LIMIT = 64 * 1024
BUFFER_LIMIT = 256 * 1024

CONFIRMED = 'confirmed'
REJECTED = 'rejected'

_XML_NAMESPACE = 'http://www.w3.org/XML/1998/namespace'
_TEXT_FIELDS = frozenset((
    'series', 'number', 'key', 'title', 'body', 'access', 'model', 'effective', 'withdrawn'))
_RANGE_FIELDS = frozenset(('serials', 'firmware'))
_TRUNCATION_MESSAGES = frozenset((
    expat_errors.XML_ERROR_NO_ELEMENTS,
    expat_errors.XML_ERROR_UNCLOSED_TOKEN,
    expat_errors.XML_ERROR_PARTIAL_CHAR,
    expat_errors.XML_ERROR_UNCLOSED_CDATA_SECTION,
))
_INTEGER = re.compile(r'[0-9]+')
_DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
_FIRMWARE = re.compile(r'([0-9]+)\.([0-9]+)\.([0-9]+)')
_XML_SPACE = ' \t\r\n'
_BASE_SCOPE = {'xml': _XML_NAMESPACE, '': None}


@dataclass(frozen=True)
class Receipt:
    """单个批次的回执；成功回执限定工单查询的可查范围。"""
    number: str | None
    status: str
    category: str | None = None
    position: int | None = None
    _owner: object = field(default=None, compare=False, repr=False)
    _scope: int | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class Termination:
    """交付终止结果：终止类别与文档字节位置。"""
    category: str
    position: int


class _Terminate(Exception):
    def __init__(self, category, position):
        super().__init__(category, position)
        self.category = category
        self.position = position


@dataclass
class _BatchState:
    number: str | None
    model: str | None
    start: int
    revisions: list = field(default_factory=list)
    problems: list = field(default_factory=list)


@dataclass
class _RevisionState:
    start: int
    fields: dict = field(default_factory=dict)
    ranges: dict = field(default_factory=dict)


@dataclass
class _RevisionRecord:
    identity: tuple | None
    key: str | None
    key_pos: int
    revision_pos: int
    bulletin: BulletinRevision | None


class DeliveryReceiver:
    """持续接收同一来源的 XML 交付流，逐批签发回执并维护可查档案。

    每个完整批次确认或拒收后得到独立回执；确认批次以整批进入工单检索。
    交付每批原始 XML 至多 64 KiB，待处理输入缓冲预算 256 KiB，超过限额
    即终止交付，已确认批次保留可查。
    """

    def __init__(self):
        self._receipts = []
        self._termination = None
        self._closed = False
        self._done = False
        self._fed = 0
        self._processed = 0
        self._confirmed = []
        self._keys = set()
        self._identities = set()
        self._archives = {}
        self._token = object()
        self._expat = expat.ParserCreate()
        self._expat.StartElementHandler = self._start_element
        self._expat.EndElementHandler = self._end_element
        self._expat.CharacterDataHandler = self._character_data
        self._expat.StartDoctypeDeclHandler = self._doctype_decl
        self._expat.XmlDeclHandler = self._xml_decl
        self._gate = bytearray()
        self._gate_done = False
        self._ns_scopes = []
        self._frames = []
        self._root_seen = False
        self._batch = None
        self._retained = bytearray()
        self._retained_base = 0

    @property
    def receipts(self):
        return tuple(self._receipts)

    @property
    def termination(self):
        return self._termination

    @property
    def closed(self):
        return self._closed

    def feed(self, chunk):
        """送入下一块交付内容，返回本块内完成的批次回执。"""
        if self._termination is not None:
            raise ValueError('交付已终止')
        if self._closed:
            raise ValueError('交付已关闭')
        if isinstance(chunk, str):
            data = chunk.encode('utf-8')
        elif isinstance(chunk, (bytes, bytearray, memoryview)):
            data = bytes(chunk)
        else:
            raise TypeError('交付块须为字节或文本')
        before = len(self._receipts)
        self._consume(data)
        self._check_budget()
        return tuple(self._receipts[before:])

    def close(self):
        """结束交付；仍有未闭合内容时按截断终止。"""
        if self._termination is not None or self._closed:
            return
        self._closed = True
        self._flush_gate()
        if self._termination is None:
            try:
                self._expat.Parse(b'', True)
            except _Terminate as stop:
                self._termination = Termination(stop.category, stop.position)
            except expat.ExpatError as error:
                self._map_error(error)
        self._check_budget()

    def find_for_ticket(self, receipt, symptom, asset, service_date, *,
                        role='crew', aliases=None, limit=8):
        """按一张成功回执限定的可查范围检索工单证据。"""
        archive = self._archive_for(receipt)
        return archive.find_for_ticket(symptom, asset, service_date,
                                       role=role, aliases=aliases, limit=limit)

    def archived_revisions(self, receipt):
        """列出一张成功回执可查范围内已确认的通告修订。"""
        self._archive_for(receipt)
        return tuple(bulletin for batch in self._confirmed[:receipt._scope]
                     for bulletin in batch)

    def _archive_for(self, receipt):
        if not isinstance(receipt, Receipt) or receipt._owner is not self._token:
            raise ValueError('回执不属于本次交付')
        if receipt.status != CONFIRMED:
            raise ValueError('拒收回执不能作为查询依据')
        archive = self._archives.get(receipt._scope)
        if archive is None:
            revisions = [bulletin for batch in self._confirmed[:receipt._scope]
                         for bulletin in batch]
            archive = BulletinArchive(revisions)
            self._archives[receipt._scope] = archive
        return archive

    # -- 输入接收与限额 -------------------------------------------------

    def _consume(self, data):
        self._fed += len(data)
        if not self._gate_done:
            self._gate += data
            if len(self._gate) < 2:
                return
            data = bytes(self._gate)
            self._gate.clear()
            self._gate_done = True
            if data[0] == 0 or data[:2] in (b'\xff\xfe', b'\xfe\xff', b'<\x00'):
                self._termination = Termination('encoding', 0)
                return
        self._parse(data)

    def _flush_gate(self):
        if self._gate_done:
            return
        self._gate_done = True
        data = bytes(self._gate)
        self._gate.clear()
        if data:
            self._parse(data)

    def _parse(self, data):
        if not data:
            return
        self._retained += data
        try:
            self._expat.Parse(data, False)
        except _Terminate as stop:
            self._termination = Termination(stop.category, stop.position)
        except expat.ExpatError as error:
            self._map_error(error)
        self._trim_retained()

    def _trim_retained(self):
        if self._termination is not None:
            return
        keep_from = self._expat.CurrentByteIndex
        if self._batch is not None:
            keep_from = min(keep_from, self._batch.start)
        if keep_from > self._retained_base:
            del self._retained[:keep_from - self._retained_base]
            self._retained_base = keep_from

    def _map_error(self, error):
        if expat.ErrorString(error.code) in _TRUNCATION_MESSAGES:
            self._termination = Termination('truncated', self._fed)
        else:
            self._termination = Termination('syntax', self._expat.ErrorByteIndex)

    def _check_budget(self):
        if (self._termination is None and not self._done
                and self._fed - self._processed > BUFFER_LIMIT):
            self._termination = Termination('buffer-limit', self._fed)

    def _check_batch_size(self, position):
        if self._batch is not None and position - self._batch.start > BATCH_LIMIT:
            raise _Terminate('batch-too-large', self._batch.start + BATCH_LIMIT)

    # -- 解析事件 -------------------------------------------------------

    def _doctype_decl(self, name, sysid, pubid, internal_subset):
        raise _Terminate('doctype', self._expat.CurrentByteIndex)

    def _xml_decl(self, version, encoding, standalone):
        if encoding is not None and encoding.lower() != 'utf-8':
            raise _Terminate('encoding', self._expat.CurrentByteIndex)

    def _start_element(self, rawname, attrs):
        position = self._expat.CurrentByteIndex
        self._check_batch_size(position)
        uri, local, expanded = self._push_scope(rawname, attrs, position)
        if not self._root_seen:
            self._root_seen = True
            if (uri, local) != (NAMESPACE, 'delivery'):
                raise _Terminate('protocol', position)
            self._frames.append(('delivery',))
            return
        kind = self._frames[-1][0]
        if kind == 'delivery':
            if (uri, local) == (NAMESPACE, 'batch'):
                self._begin_batch(position, expanded)
            else:
                raise _Terminate('protocol', position)
        elif kind == 'batch':
            if (uri, local) == (NAMESPACE, 'revision'):
                self._frames.append(('revision', _RevisionState(position)))
            else:
                self._problem(position, 'invalid')
                self._frames.append(('skip',))
        elif kind == 'revision':
            if uri == NAMESPACE and local in _TEXT_FIELDS:
                self._frames.append(('field', local, position, []))
            elif uri == NAMESPACE and local in _RANGE_FIELDS:
                self._frames.append(('range', local, position, expanded))
            else:
                self._problem(position, 'invalid')
                self._frames.append(('skip',))
        else:
            if kind in ('field', 'range'):
                self._problem(position, 'invalid')
            self._frames.append(('skip',))

    def _end_element(self, rawname):
        position = self._expat.CurrentByteIndex
        self._check_batch_size(position)
        self._ns_scopes.pop()
        frame = self._frames.pop()
        kind = frame[0]
        if kind == 'delivery':
            self._done = True
            self._processed = position + len(rawname.encode('utf-8')) + 3
        elif kind == 'batch':
            batch = frame[1]
            end = self._batch_end(position, rawname)
            if end - batch.start > BATCH_LIMIT:
                raise _Terminate('batch-too-large', batch.start + BATCH_LIMIT)
            self._processed = end
            self._batch = None
            self._finish_batch(batch)
        elif kind == 'revision':
            self._finish_revision(frame[1])
        elif kind == 'field':
            _, name, start, parts = frame
            self._store_field(name, ''.join(parts), start)
        elif kind == 'range':
            _, name, start, attrs = frame
            self._store_range(name, attrs, start)

    def _batch_end(self, position, rawname):
        raw = rawname.encode('utf-8')
        relative = position - self._retained_base
        if bytes(self._retained[relative:relative + 2 + len(raw)]) == b'</' + raw:
            close = self._retained.index(b'>', relative) + 1
            return self._retained_base + close
        return position

    def _character_data(self, text):
        position = self._expat.CurrentByteIndex
        self._check_batch_size(position)
        if not self._frames:
            return
        frame = self._frames[-1]
        kind = frame[0]
        if kind == 'field':
            frame[3].append(text)
        elif kind == 'skip':
            return
        elif kind == 'delivery':
            if text.strip(_XML_SPACE):
                raise _Terminate('protocol', _text_position(position, text))
        elif text.strip(_XML_SPACE):
            self._problem(_text_position(position, text), 'invalid')

    # -- 命名空间 -------------------------------------------------------

    def _push_scope(self, rawname, attrs, position):
        parent = self._ns_scopes[-1] if self._ns_scopes else _BASE_SCOPE
        scope = parent
        for name, value in attrs.items():
            if name == 'xmlns' or name.startswith('xmlns:'):
                if scope is parent:
                    scope = dict(parent)
                prefix = name[6:] if ':' in name else ''
                if prefix:
                    if not value:
                        raise _Terminate('syntax', position)
                    scope[prefix] = value
                else:
                    scope[''] = value or None
        self._ns_scopes.append(scope)
        uri, local = self._expand(rawname, scope, position, False)
        expanded = {}
        for name, value in attrs.items():
            if name == 'xmlns' or name.startswith('xmlns:'):
                continue
            key = self._expand(name, scope, position, True)
            if key in expanded:
                raise _Terminate('syntax', position)
            expanded[key] = value
        return uri, local, expanded

    def _expand(self, qname, scope, position, attribute):
        if ':' in qname:
            prefix, local = qname.split(':', 1)
            if ':' in local or prefix == 'xmlns':
                raise _Terminate('syntax', position)
            uri = scope.get(prefix)
            if uri is None:
                raise _Terminate('syntax', position)
            return uri, local
        if attribute:
            return None, qname
        return scope.get(''), qname

    # -- 批次与修订装配 --------------------------------------------------

    def _begin_batch(self, position, attrs):
        number = attrs.get((None, 'number'))
        model = attrs.get((None, 'model'))
        self._batch = _BatchState(number.strip() if number else None,
                                  model.strip() if model else None, position)
        if not self._batch.number:
            self._batch.number = None
            self._problem(position, 'invalid')
        if not self._batch.model:
            self._batch.model = None
            self._problem(position, 'invalid')
        self._frames.append(('batch', self._batch))

    def _problem(self, position, category):
        if self._batch is not None:
            self._batch.problems.append((position, category))

    def _store_field(self, name, text, position):
        revision = self._frames[-1][1]
        if name in revision.fields:
            self._problem(position, 'invalid')
        else:
            revision.fields[name] = (text, position)

    def _store_range(self, name, attrs, position):
        revision = self._frames[-1][1]
        if name in revision.ranges:
            self._problem(position, 'invalid')
        else:
            revision.ranges[name] = (attrs, position)

    def _finish_revision(self, revision):
        batch = self._batch
        fields, ranges = revision.fields, revision.ranges
        ok = True

        def fail(position, category='invalid'):
            nonlocal ok
            ok = False
            self._problem(position, category)

        def text_of(name):
            item = fields.get(name)
            return item[0] if item is not None else None

        def pos_of(name):
            item = fields.get(name)
            return item[1] if item is not None else revision.start

        def stripped(name):
            text = text_of(name)
            return text.strip() if text is not None else None

        for name in ('series', 'number', 'key', 'title', 'body', 'effective'):
            if name not in fields:
                fail(revision.start)
        for name in ('serials', 'firmware'):
            if name not in ranges:
                fail(revision.start)

        series = stripped('series')
        if series is not None and not series:
            fail(pos_of('series'))
            series = None
        number = None
        if stripped('number') is not None:
            if _INTEGER.fullmatch(stripped('number')):
                number = int(stripped('number'))
                if number < 1:
                    fail(pos_of('number'))
                    number = None
            else:
                fail(pos_of('number'))
        key = stripped('key')
        if key is not None and not key:
            fail(pos_of('key'))
            key = None
        title = text_of('title')
        if title is not None and not title.strip():
            fail(pos_of('title'))
            title = None
        body = text_of('body')
        access = stripped('access')
        if access is None:
            access = 'crew'
        elif access not in ('crew', 'lead'):
            fail(pos_of('access'))
            access = None
        model = stripped('model')
        if model is not None and not model:
            fail(pos_of('model'))
            model = None
        if model is None:
            model = batch.model
        if model is None:
            fail(revision.start)
        effective = self._parse_date(stripped('effective'), pos_of('effective'), fail)
        withdrawn = self._parse_date(stripped('withdrawn'), pos_of('withdrawn'), fail)
        if effective is not None and withdrawn is not None and withdrawn <= effective:
            fail(pos_of('withdrawn'))
        serials = self._parse_serials(ranges.get('serials'), fail)
        introduced, retired = self._parse_firmware(ranges.get('firmware'), fail)

        identity = (series, number) if series is not None and number is not None else None
        bulletin = None
        if ok:
            try:
                notice = Notice(key, title, body, frozenset((model,)), access)
                bulletin = BulletinRevision(series, number, notice, effective, serials,
                                            introduced, retired, withdrawn)
            except ValueError:
                self._problem(revision.start, 'invalid')
        batch.revisions.append(_RevisionRecord(
            identity, key, pos_of('key'), revision.start, bulletin))

    def _parse_date(self, text, position, fail):
        if text is None:
            return None
        if _DATE.fullmatch(text):
            try:
                return date.fromisoformat(text)
            except ValueError:
                pass
        fail(position)
        return None

    def _parse_serials(self, item, fail):
        if item is None:
            return None
        attrs, position = item
        first = self._parse_count(attrs.get((None, 'first')), position, fail)
        last = self._parse_count(attrs.get((None, 'last')), position, fail)
        if first is None or last is None:
            return None
        if first < 1 or first > last:
            fail(position, 'invalid-range')
            return None
        return first, last

    def _parse_count(self, text, position, fail):
        if text is None or not _INTEGER.fullmatch(text.strip()):
            fail(position)
            return None
        return int(text.strip())

    def _parse_firmware(self, item, fail):
        if item is None:
            return None, None
        attrs, position = item

        def version(name, required):
            text = attrs.get((None, name))
            if text is None:
                if required:
                    fail(position)
                return None
            match = _FIRMWARE.fullmatch(text.strip())
            if match is None:
                fail(position)
                return None
            return Firmware(*(int(part) for part in match.groups()))

        introduced = version('introduced', True)
        retired = version('retired', False)
        if introduced is not None and retired is not None and retired <= introduced:
            fail(position, 'invalid-range')
        return introduced, retired

    def _finish_batch(self, batch):
        seen_identities = set()
        seen_keys = set()
        for record in batch.revisions:
            if record.identity is not None:
                if record.identity in seen_identities or record.identity in self._identities:
                    batch.problems.append((record.revision_pos, 'duplicate-revision'))
                seen_identities.add(record.identity)
            if record.key is not None:
                if record.key in seen_keys or record.key in self._keys:
                    batch.problems.append((record.key_pos, 'collision'))
                seen_keys.add(record.key)
        if batch.problems:
            position, category = min(batch.problems)
            self._receipts.append(Receipt(batch.number, REJECTED, category, position,
                                          self._token, None))
            return
        self._confirmed.append(tuple(record.bulletin for record in batch.revisions))
        for record in batch.revisions:
            self._identities.add(record.identity)
            self._keys.add(record.key)
        self._receipts.append(Receipt(batch.number, CONFIRMED, None, None,
                                      self._token, len(self._confirmed)))


def _text_position(position, text):
    stripped = text.lstrip(_XML_SPACE)
    return position + len(text[:len(text) - len(stripped)].encode('utf-8'))
