; benchmark generated from python API
(set-info :status unknown)
(declare-fun argv_length () Int)
(declare-fun second_matches () Bool)
(declare-fun first_matches () Bool)
(assert
 (>= argv_length 0))
(assert
 (let (($x104 (= argv_length 2)))
(let (($x497 (and $x104 first_matches second_matches)))
(let (($x239 (not (and first_matches second_matches))))
(let (($x236 (or (and (distinct argv_length 2) true) $x239)))
(= $x236 $x497))))))
(check-sat)
