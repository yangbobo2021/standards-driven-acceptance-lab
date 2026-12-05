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
(let ((?x2568 (mod ?x12 100)))
(let ((?x2592 (mod ?x2568 10)))
(let ((?x2759 (ite $x10 (- 1) 1)))
(let ((?x2770 (* (+ (+ (* (div ?x12 100) 100) (* (div ?x2568 10) 10)) ?x2592) ?x2759)))
(or (and (distinct ?x2770 ?x9) true) (and (distinct (* ?x2759 ?x12) ?x9) true) (and (= ?x9 0) $x10) (< (div ?x2568 10) 0) (> (div ?x2568 10) 9) (< ?x2592 0) (> ?x2592 9))))))))))
(check-sat)
