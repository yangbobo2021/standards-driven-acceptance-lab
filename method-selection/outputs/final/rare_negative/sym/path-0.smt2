; benchmark generated from python API
(set-info :status unknown)
(declare-fun clearing_cents () Int)
(declare-fun ledger_cents () Int)
(assert
 (and (and (>= ledger_cents (- 99999999999999)) (<= ledger_cents 99999999999999)) (and (>= clearing_cents (- 99999999999999)) (<= clearing_cents 99999999999999))))
(assert
 (let ((?x2661 (- ledger_cents clearing_cents)))
(let (($x2046 (< 10 (ite (< ?x2661 0) (- ?x2661) ?x2661))))
(and true (not $x2046)))))
(check-sat)
