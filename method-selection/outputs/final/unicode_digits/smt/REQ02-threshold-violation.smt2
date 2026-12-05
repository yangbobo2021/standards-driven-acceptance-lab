; benchmark generated from python API
(set-info :status unknown)
(declare-fun clearing_cents () Int)
(declare-fun ledger_cents () Int)
(assert
 (and (and (>= ledger_cents (- 99999999999999)) (<= ledger_cents 99999999999999)) (and (>= clearing_cents (- 99999999999999)) (<= clearing_cents 99999999999999))))
(assert
 (let (($x2661 (or (< (- ledger_cents clearing_cents) (- 10)) (> (- ledger_cents clearing_cents) 10))))
(let ((?x9 (- ledger_cents clearing_cents)))
(let (($x10 (< ?x9 0)))
(let ((?x12 (ite $x10 (- ?x9) ?x9)))
(let (($x28 (or (< 10 ?x12))))
(xor $x28 $x2661)))))))
(check-sat)
