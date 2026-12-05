; benchmark generated from python API
(set-info :status unknown)
(declare-fun clearing_cents () Int)
(declare-fun ledger_cents () Int)
(assert
 (and (and (>= ledger_cents (- 99999999999999)) (<= ledger_cents 99999999999999)) (and (>= clearing_cents (- 99999999999999)) (<= clearing_cents 99999999999999))))
(assert
 (let ((?x24 (- ledger_cents clearing_cents)))
(let (($x25 (< ?x24 0)))
(let ((?x30 (ite $x25 (- ?x24) ?x24)))
(let ((?x439 (mod ?x30 100)))
(let ((?x341 (mod ?x439 10)))
(let ((?x148 (ite $x25 (- 1) 1)))
(let ((?x1576 (* (+ (+ (* (div ?x30 100) 100) (* (div ?x439 10) 10)) ?x341) ?x148)))
(or (and (distinct ?x1576 ?x24) true) (and (distinct (* ?x148 ?x30) ?x24) true) (and (= ?x24 0) $x25) (< (div ?x439 10) 0) (> (div ?x439 10) 9) (< ?x341 0) (> ?x341 9))))))))))
(check-sat)
