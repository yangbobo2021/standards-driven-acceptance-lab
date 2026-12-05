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
(let ((?x1714 (mod ?x55 100)))
(let ((?x1160 (mod ?x1714 10)))
(let ((?x23 (ite $x50 (- 1) 1)))
(let ((?x28 (* (+ (+ (* (div ?x55 100) 100) (* (div ?x1714 10) 10)) ?x1160) ?x23)))
(or (and (distinct ?x28 ?x2759) true) (and (distinct (* ?x23 ?x55) ?x2759) true) (and (= ?x2759 0) $x50) (< (div ?x1714 10) 0) (> (div ?x1714 10) 9) (< ?x1160 0) (> ?x1160 9))))))))))
(check-sat)
