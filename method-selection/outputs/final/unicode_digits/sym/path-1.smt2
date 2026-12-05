; benchmark generated from python API
(set-info :status unknown)
(declare-fun clearing_cents () Int)
(declare-fun ledger_cents () Int)
(assert
 (and (and (>= ledger_cents (- 99999999999999)) (<= ledger_cents 99999999999999)) (and (>= clearing_cents (- 99999999999999)) (<= clearing_cents 99999999999999))))
(assert
 (let ((?x50 (- ledger_cents clearing_cents)))
(let (($x7 (< 10 (ite (< ?x50 0) (- ?x50) ?x50))))
(not $x7))))
(check-sat)
