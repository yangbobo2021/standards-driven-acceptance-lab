; benchmark generated from python API
(set-info :status unknown)
(declare-fun clearing_cents () Int)
(declare-fun ledger_cents () Int)
(assert
 (and (and (>= ledger_cents (- 99999999999999)) (<= ledger_cents 99999999999999)) (and (>= clearing_cents (- 99999999999999)) (<= clearing_cents 99999999999999))))
(assert
 (let (($x2271 (= 27182818284590 ledger_cents)))
(let (($x2759 (and true $x2271)))
(let ((?x2661 (- ledger_cents clearing_cents)))
(let (($x2046 (< 10 (ite (< ?x2661 0) (- ?x2661) ?x2661))))
(let (($x1857 (and true $x2046)))
(and $x1857 (and $x2759 (not (= 27182818284601 clearing_cents))))))))))
(check-sat)
