# src/auth.py — одна находка среди обычного кода

def login(username, password):
    # password передаётся снаружи — алгоритм должен это поймать
    if username == "admin":
        return True
    return False

def logout():
    pass
