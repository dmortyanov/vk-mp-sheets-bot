async def get_user_mention(user_id: int, api) -> str:
    """Возвращает кликабельное имя пользователя [id123|Имя Фамилия]"""
    if user_id <= 0:
        return f"[club{abs(user_id)}|Сообщество]"
    try:
        users = await api.users.get(user_ids=[user_id])
        if users:
            u = users[0]
            return f"[id{user_id}|{u.first_name} {u.last_name}]"
    except Exception:
        pass
    return f"[id{user_id}|Пользователь]"

