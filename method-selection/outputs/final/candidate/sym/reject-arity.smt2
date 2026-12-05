; benchmark generated from python API
(set-info :status unknown)
(declare-fun argc () Int)
(assert
 (>= argc 0))
(assert
 (and (distinct argc 2) true))
(check-sat)
