; benchmark generated from python API
(set-info :status unknown)
(declare-fun clearing_cents () Int)
(declare-fun ledger_cents () Int)
(assert
 (and (and (>= ledger_cents (- 99999999999999)) (<= ledger_cents 99999999999999)) (and (>= clearing_cents (- 99999999999999)) (<= clearing_cents 99999999999999))))
(assert
 (let ((?x16 (- ledger_cents clearing_cents)))
(let (($x22 (< 10 (ite (< ?x16 0) (- ?x16) ?x16))))
(not $x22))))
(check-sat)
