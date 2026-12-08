"""Apply maintenance bulletin effectivity before gathering search evidence."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from .documents import Notice
from .eligibility import allowed
from .index import build_index
from .search import search
from .results import Hit


@dataclass(frozen=True, order=True)
class Firmware:
    major: int
    minor: int
    patch: int

    def __post_init__(self):
        if any(type(part) is not int or part < 0 for part in (self.major, self.minor, self.patch)):
            raise ValueError('固件版本需包含三段非负整数')


@dataclass(frozen=True)
class Asset:
    model: str
    serial: int
    firmware: Firmware

    def __post_init__(self):
        if not self.model.strip() or type(self.serial) is not int or self.serial < 1:
            raise ValueError('工单需要有效机型和设备序列号')


@dataclass(frozen=True)
class BulletinRevision:
    series: str
    revision: int
    notice: Notice
    effective: date
    serials: tuple[int, int]
    introduced_in: Firmware
    retired_in: Firmware | None = None
    withdrawn: date | None = None

    def __post_init__(self):
        first, last = self.serials
        if not self.series.strip() or type(self.revision) is not int or self.revision < 1:
            raise ValueError('通告需要系列编号及正整数修订号')
        if any(type(n) is not int for n in self.serials) or not 1 <= first <= last:
            raise ValueError('序列号适用范围无效')
        if self.retired_in is not None and self.retired_in <= self.introduced_in:
            raise ValueError('固件适用范围无效')
        if self.withdrawn is not None and self.withdrawn <= self.effective:
            raise ValueError('撤回日期必须晚于生效日期')

    def applies(self, asset: Asset, on: date) -> bool:
        first, last = self.serials
        return (self.effective <= on and asset.model in self.notice.models
                and first <= asset.serial <= last and asset.firmware >= self.introduced_in
                and (self.retired_in is None or asset.firmware < self.retired_in))


class BulletinArchive:
    def __init__(self, revisions):
        groups = defaultdict(list)
        identities = set()
        notice_keys = set()
        for bulletin in revisions:
            identity = bulletin.series, bulletin.revision
            if identity in identities or bulletin.notice.key in notice_keys:
                raise ValueError('通告修订或正文编号重复')
            identities.add(identity)
            notice_keys.add(bulletin.notice.key)
            groups[bulletin.series].append(bulletin)
        self._groups = tuple(tuple(sorted(group, key=lambda b: b.revision, reverse=True))
                             for group in groups.values())

    def find_for_ticket(self, symptom: str, asset: Asset, service_date: date, *,
                        role='crew', aliases=None, limit=8):
        if role not in {'crew', 'lead'}:
            raise ValueError('未知工单角色')
        released = {}
        for revisions in self._groups:
            current = next((revision for revision in revisions if revision.applies(asset, service_date)), None)
            if current is None or (current.withdrawn is not None and service_date >= current.withdrawn):
                continue
            # An effective revision supersedes prior instructions even when access is restricted.
            if allowed(current.notice, asset.model, role):
                released[current.notice.key] = current
        visible_index = build_index(item.notice for item in released.values())
        hits = search(visible_index, symptom, model=asset.model, role=role, aliases=aliases, limit=limit)
        return tuple(TicketEvidence(released[hit.key].series, released[hit.key].revision,
                                    released[hit.key].effective, hit) for hit in hits)


@dataclass(frozen=True)
class TicketEvidence:
    series: str
    revision: int
    effective: date
    hit: Hit
