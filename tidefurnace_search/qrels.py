"""验证查询级相关性判断和等级定义。"""

def validate(judgments):
    clean = {}
    for key, grade in judgments.items():
        if not isinstance(key, str) or type(grade) is not int or not 0 <= grade <= 3:
            raise ValueError('通告级相关性须是 0 到 3 的整数')
        clean[key] = grade
    return clean
