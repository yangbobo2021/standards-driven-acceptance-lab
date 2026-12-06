def advance(locked, retries, event):
    if event == "lock":
        locked = True
    elif event == "reset":
        locked = False
    elif event == "retry":
        retries = (retries + 1) % 4
        if retries == 0: locked = False
    return locked, retries, not locked
