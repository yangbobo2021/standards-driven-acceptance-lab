; benchmark generated from python API
(set-info :status unknown)
(declare-fun count () Int)
(declare-fun right_valid () Bool)
(declare-fun left_valid () Bool)
(assert
 (>= count 0))
(assert
 (let (($x1317 (= count 2)))
(let (($x772 (and $x1317 left_valid right_valid)))
(let (($x2297 (or (and (distinct count 2) true) (or (not left_valid) (not right_valid)))))
(let (($x2155 (not $x2297)))
(xor $x2155 $x772))))))
(check-sat)
