def advance(locked, retries, event):
    if event == "lock":
        locked = True
    elif event == "reset":
        locked = False
    elif event == "retry":
        retries = (retries + 1) % 3
        pass
    return locked, retries, not locked
