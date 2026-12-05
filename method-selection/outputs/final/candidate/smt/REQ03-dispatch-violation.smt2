; benchmark generated from python API
(set-info :status unknown)
(declare-fun count () Int)
(declare-fun right_valid () Bool)
(declare-fun left_valid () Bool)
(assert
 (>= count 0))
(assert
 (let (($x41 (= count 2)))
(let (($x42 (and $x41 left_valid right_valid)))
(let (($x40 (or (and (distinct count 2) true) (or (not left_valid) (not right_valid)))))
(let (($x39 (not $x40)))
(xor $x39 $x42))))))
(check-sat)
