; benchmark generated from python API
(set-info :status unknown)
(declare-fun major () Int)
(declare-fun minor () Int)
(assert
 (>= major 0))
(assert
 (<= major 999999999999))
(assert
 (>= minor 0))
(assert
 (<= minor 99))
(assert
 (or (> (+ (* 100 major) minor) 99999999999999) (< (+ (* 100 major) minor) 0)))
(check-sat)
