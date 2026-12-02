# Validación con tomate de referencia T01

**Video:** `SET1-SOLO-TOMATES.mp4` · **Montaje:** SET1 · **Resolución:** 640×360
**Escala:** 0.6882 px/mm (obtenida del ancho de la banda, independiente del tomate) · **Calibración validada:** no
**Zona de medición:** x=50, y=50, ancho=540, alto=380 px · **Dimensión:** ancho_bbox
**Frames:** 241 con el tomate seguido, 133 usados (completo y dentro de la zona)

**Referencia:** pie de metro = 65.0 mm · balanza = 199.0 g

## Calibre frente a pie de metro

| Método | Mediana (mm) | Desv. est. entre frames (mm) | P5 – P95 (mm) | Error (mm) | Error (%) |
|---|---|---|---|---|---|
| Sin corrección de altura | 91.55 | 9.53 | 81.38 – 114.80 | +26.55 | +40.8 % |
| Con corrección (H = 825 mm) | 86.74 | 8.50 | 77.55 – 107.33 | +21.74 | +33.4 % |

## Peso estimado frente a balanza

Modelo: m = 0.000414872 · d^2.9750 (peso-tomate-n30, n = 30, R² = 0.9827, RMSE LOO = 4.39 g)

| Entrada al modelo | d (mm) | Peso estimado (g) | Error (g) | Error (%) |
|---|---|---|---|---|
| Diámetro real (error solo del modelo) | 65.00 | 102.7 | -96.35 | -48.4 % |
| Diámetro por visión (error del sistema) | 86.74 | 242.2 | +43.19 | +21.7 % |

Dominio del modelo: 47.7 – 77.3 mm → el diámetro medido **queda FUERA** del dominio.

## Condiciones de uso y limitaciones

- La masa entregada es **estimada a partir del calibre aparente, no medida**.
- El modelo de peso vale para anchos entre 47.7 y 77.3 mm (dominio de ajuste, n = 30); fuera de ese rango no se extrapola.
- La validación externa del calibre y del peso se hizo con **un solo ejemplar** (65.0 mm) medido en 133 frames.
  Esto cuantifica el sesgo y la repetibilidad en ese diámetro, pero **no** basta para afirmar el error en todo el rango
  del perfil (30.0–102.0 mm). Ese rango queda como **no validado** fuera del punto ensayado.
- Medición válida solo dentro de la zona de medición, con la máscara completa (sin tocar el borde), en el montaje y resolución indicados.
- Trabajo pendiente: repetir con 10–15 ejemplares que cubran el rango completo.
