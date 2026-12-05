; benchmark generated from python API
(set-info :status unknown)
(declare-fun clearing_cents () Int)
(declare-fun ledger_cents () Int)
(assert
 (and (and (>= ledger_cents (- 99999999999999)) (<= ledger_cents 99999999999999)) (and (>= clearing_cents (- 99999999999999)) (<= clearing_cents 99999999999999))))
(assert
 (let ((?x2759 (- ledger_cents clearing_cents)))
(let (($x50 (< ?x2759 0)))
(let ((?x55 (ite $x50 (- ?x2759) ?x2759)))
(>= ?x55 1000000000000000)))))
(check-sat)
