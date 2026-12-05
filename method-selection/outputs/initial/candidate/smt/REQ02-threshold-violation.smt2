; benchmark generated from python API
(set-info :status unknown)
(declare-fun clearing_cents () Int)
(declare-fun ledger_cents () Int)
(assert
 (and (and (>= ledger_cents (- 99999999999999)) (<= ledger_cents 99999999999999)) (and (>= clearing_cents (- 99999999999999)) (<= clearing_cents 99999999999999))))
(assert
 (let (($x1420 (or (< (- ledger_cents clearing_cents) (- 10)) (> (- ledger_cents clearing_cents) 10))))
(let ((?x24 (- ledger_cents clearing_cents)))
(let (($x25 (< ?x24 0)))
(let ((?x30 (ite $x25 (- ?x24) ?x24)))
(let (($x1563 (or (< 10 ?x30))))
(xor $x1563 $x1420)))))))
(check-sat)
