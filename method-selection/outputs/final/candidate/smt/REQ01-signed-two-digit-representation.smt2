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
(let ((?x55 (mod ?x30 100)))
(let ((?x8 (mod ?x55 10)))
(let ((?x14 (ite $x25 (- 1) 1)))
(let ((?x15 (* (+ (+ (* (div ?x30 100) 100) (* (div ?x55 10) 10)) ?x8) ?x14)))
(or (and (distinct ?x15 ?x24) true) (and (distinct (* ?x14 ?x30) ?x24) true) (and (= ?x24 0) $x25) (< (div ?x55 10) 0) (> (div ?x55 10) 9) (< ?x8 0) (> ?x8 9))))))))))
(check-sat)
