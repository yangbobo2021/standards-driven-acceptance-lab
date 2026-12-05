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
(let (($x56 (and (and (distinct ?x9 0) true) (and (distinct (< (ite $x11 (- 1) 1) 0) $x11) true))))
(let ((?x13 (ite $x11 (- ?x9) ?x9)))
(let ((?x16 (mod ?x13 100)))
(let ((?x48 (+ (* 100 (div ?x13 100)) ?x16)))
(let ((?x19 (ite $x11 (- 1) 1)))
(or (and (distinct (* ?x19 ?x48) ?x9) true) $x56)))))))))
(check-sat)
