; benchmark generated from python API
(set-info :status unknown)
(declare-fun count () Int)
(declare-fun right_valid () Bool)
(declare-fun left_valid () Bool)
(assert
 (>= count 0))
(assert
 (let (($x22 (= count 2)))
(let (($x1575 (and $x22 left_valid right_valid)))
(let (($x19 (or (and (distinct count 2) true) (or (not left_valid) (not right_valid)))))
(let (($x20 (not $x19)))
(xor $x20 $x1575))))))
(check-sat)
