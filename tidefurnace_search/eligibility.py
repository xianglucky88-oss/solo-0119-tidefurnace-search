"""按机型与角色筛选可见通告。"""

ROLES = frozenset({'crew', 'lead'})


def allowed(notice, model, role):
    if role not in ROLES:
        raise ValueError('未知查询角色')
    model_matches = model is None or model in notice.models
    access_matches = notice.access == 'crew' or role == 'lead'
    return model_matches and access_matches


def visible_keys(notices, model, role):
    """返回该次查询可见的通告编号，保持索引内确定次序。"""
    if role not in ROLES:
        raise ValueError('未知查询角色')
    return tuple(key for key, notice in notices.items() if allowed(notice, model, role))
