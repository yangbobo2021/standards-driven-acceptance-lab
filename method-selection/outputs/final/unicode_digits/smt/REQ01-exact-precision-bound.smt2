; benchmark generated from python API
(set-info :status unknown)
(declare-fun clearing_cents () Int)
(declare-fun ledger_cents () Int)
(assert
 (and (and (>= ledger_cents (- 99999999999999)) (<= ledger_cents 99999999999999)) (and (>= clearing_cents (- 99999999999999)) (<= clearing_cents 99999999999999))))
(assert
 (let ((?x9 (- ledger_cents clearing_cents)))
(let (($x10 (< ?x9 0)))
(let ((?x12 (ite $x10 (- ?x9) ?x9)))
(>= ?x12 1000000000000000)))))
(check-sat)
