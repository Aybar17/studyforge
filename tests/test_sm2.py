"""Algoritmo SM-2."""

import pytest

from studyforge.quiz_engine import MIN_EF, SM2State, sm2

# =========================================================================== #
# SM-2
# =========================================================================== #


class TestSM2:
    def test_primeras_repeticiones(self):
        s = sm2(SM2State(), 5)
        assert (s.repetitions, s.interval) == (1, 1)
        assert s.easiness == pytest.approx(2.6)
        s = sm2(s, 5)
        assert (s.repetitions, s.interval) == (2, 6)

    def test_tercera_usa_ef(self):
        s = sm2(SM2State(2, 6, 2.5), 4)
        assert s.interval == 15  # round(6 * 2.5)
        assert s.easiness == pytest.approx(2.5)  # q=4 no cambia EF

    def test_fallo_reinicia(self):
        s = sm2(SM2State(5, 40, 2.5), 2)
        assert (s.repetitions, s.interval) == (0, 1)
        assert s.easiness == pytest.approx(2.5 - 0.32)

    def test_q3_baja_ef(self):
        assert sm2(SM2State(), 3).easiness == pytest.approx(2.36)

    def test_ef_minimo(self):
        s = SM2State(0, 0, 1.35)
        for _ in range(5):
            s = sm2(s, 0)
        assert s.easiness == MIN_EF

    @pytest.mark.parametrize("q", [-1, 6])
    def test_calidad_invalida(self, q):
        with pytest.raises(ValueError):
            sm2(SM2State(), q)


class TestSM2Invariantes:
    def test_q3_es_el_umbral_de_acierto(self):
        assert sm2(SM2State(), 3).repetitions == 1
        assert sm2(SM2State(), 2).repetitions == 0

    def test_estado_inmutable(self):
        s = SM2State(2, 6, 2.5)
        sm2(s, 5)
        assert s == SM2State(2, 6, 2.5)

    @pytest.mark.parametrize("seed", range(20))
    def test_invariantes_en_secuencias_aleatorias(self, seed):
        import random

        rng = random.Random(seed)
        s = SM2State()
        for _ in range(200):
            s = sm2(s, rng.randint(0, 5))
            assert s.easiness >= MIN_EF
            assert s.interval >= 1
            assert s.repetitions >= 0

    def test_intervalos_crecen_con_aciertos(self):
        s, intervals = SM2State(), []
        for _ in range(8):
            s = sm2(s, 4)
            intervals.append(s.interval)
        assert intervals == sorted(intervals)
        assert intervals[:3] == [1, 6, 15]
