"""按机型与角色筛选可见通告。"""

def allowed(notice, model, role):
    if role not in {'crew', 'lead'}:
        raise ValueError('未知查询角色')
    model_matches = model is None or model in notice.models
    access_matches = notice.access == 'crew' or role == 'lead'
    return model_matches and access_matches
