; benchmark generated from python API
(set-info :status unknown)
(declare-fun count () Int)
(declare-fun right_valid () Bool)
(declare-fun left_valid () Bool)
(assert
 (>= count 0))
(assert
 (let (($x113 (= count 2)))
(let (($x74 (and $x113 left_valid right_valid)))
(let (($x200 (or (and (distinct count 2) true) (or (not left_valid) (not right_valid)))))
(let (($x181 (not $x200)))
(xor $x181 $x74))))))
(check-sat)
