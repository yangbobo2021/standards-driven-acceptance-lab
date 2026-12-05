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
 (or (> (ite (< (- a b) 0) (- (- a b)) (- a b)) 199999999999998) (>= (ite (< (- a b) 0) (- (- a b)) (- a b)) 10000000000000000000000000000)))
(check-sat)
