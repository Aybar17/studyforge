---
title: Límites y continuidad
tags: [calculo, tema2]
---

# Límites y continuidad

## Conceptos básicos

> [!definicion] Límite de una función
> Decimos que $\lim_{x \to a} f(x) = L$ si para todo $\varepsilon > 0$ existe $\delta > 0$ tal que
> $$0 < |x - a| < \delta \implies |f(x) - L| < \varepsilon$$

**Definición (Función continua).** $f$ es continua en $a$ si $\lim_{x \to a} f(x) = f(a)$.

### Teorema 2.3 (Bolzano)

Si $f$ es continua en $[a, b]$ y $f(a) \cdot f(b) < 0$, existe $c \in (a, b)$ con $f(c) = 0$.

### Demostración

Se aplica el método de bisección y el axioma del supremo.

### Ejemplo: raíz de un polinomio

$p(x) = x^3 - x - 1$ cumple $p(1) = -1 < 0$ y $p(2) = 5 > 0$, así que tiene una raíz en $(1, 2)$.

```python
# Bisección: los $ y **Teorema** de aquí no se interpretan
def biseccion(f, a, b, tol=1e-8):
    while b - a > tol:
        m = (a + b) / 2
        a, b = (a, m) if f(a) * f(m) <= 0 else (m, b)
    return (a + b) / 2
```

## Preguntas clave

P: ¿Qué falla en Bolzano si $f$ no es continua?
R: Puede saltar el cero: $f(x) = \operatorname{sgn}(x)$ en $[-1, 1]$ cambia de signo sin anularse.

¿Cuánto vale $\lim_{x \to 0} \frac{\sin x}{x}$? :: $1$
