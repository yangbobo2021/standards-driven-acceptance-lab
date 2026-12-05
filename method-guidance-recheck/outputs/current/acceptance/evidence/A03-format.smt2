; benchmark generated from python API
(set-info :status unknown)
(declare-fun a () Int)
(declare-fun b () Int)
(assert
 (>= a (- 99999999999999)))
(assert
 (<= a 99999999999999))
(assert
 (>= b (- 99999999999999)))
(assert
 (<= b 99999999999999))
(assert
 (let ((?x9 (- a b)))
(let (($x11 (< ?x9 0)))
(let ((?x13 (ite $x11 (- ?x9) ?x9)))
(let ((?x16 (mod ?x13 100)))
(let ((?x48 (+ (* 100 (div ?x13 100)) ?x16)))
(or (< (div ?x13 100) 0) (< ?x16 0) (> ?x16 99) (and (distinct ?x48 ?x13) true))))))))
(check-sat)
