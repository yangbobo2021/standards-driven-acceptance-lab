def amount(value):
    return abs(value)

def reconcile(db, request):
    with db:
        for row in request:
            db.execute("INSERT OR IGNORE INTO ledger VALUES (?, ?)", (row["id"], amount(row["cents"])))
        value, count = db.execute("SELECT SUM(cents), COUNT(*) FROM ledger").fetchone()
    return {"cents": value, "rows": count}
