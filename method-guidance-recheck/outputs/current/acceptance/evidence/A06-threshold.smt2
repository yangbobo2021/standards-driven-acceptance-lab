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
(let (($x27 (> ?x13 10)))
(and (distinct $x27 (or (< ?x9 (- 10)) (> ?x9 10))) true))))))
(check-sat)
