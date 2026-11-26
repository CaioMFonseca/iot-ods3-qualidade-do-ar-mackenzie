# 3. Resultados — tempos de resposta

**Tabela 1 — Tempos do ensaio 11CB8F666DDD, em milissegundos**

| Medição | Temperatura DHT22, faixa simulada | Umidade DHT22, faixa simulada | CO₂ fictício, faixa simulada | LED, envio até confirmação (PC) | LED, recepção até GPIO (simulado) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 3,902 a 598,589 | 3,902 a 598,589 | 3,581 a 598,268 | 3204,901 | 2220,658 |
| 2 | 15,869 a 548,720 | 15,869 a 548,720 | 15,796 a 548,647 | 3319,866 | 2320,563 |
| 3 | 16,027 a 549,720 | 16,027 a 549,720 | 15,954 a 549,647 | 3308,333 | 2300,658 |
| 4 | 15,879 a 550,001 | 15,879 a 550,001 | 15,806 a 549,928 | 3359,179 | 2328,665 |
| **Média** | **12,919 a 561,758** | **12,919 a 561,758** | **12,784 a 561,623** | **3298,070** | **2292,636** |

Fonte — Elaborada com os dados do ESP32 simulado no Wokwi, do EMQX e do coletor Python.

Cada faixa de sensor vai da detecção até o início da publicação (extremo inferior) e da detecção até o retorno do eco de recebimento do assinante MQTT (extremo superior). Os extremos delimitam a posição do recebimento na escala do relógio virtual. Temperatura e umidade compartilham a transação DHT22. O CO₂ é um valor fictício calculado a partir do ADC do potenciômetro.

Para o LED, a coluna do PC mede o envio até o retorno da confirmação depois do GPIO. Esse intervalo inclui o retorno MQTT e delimita superiormente o trecho envio–ação em tempo de parede. A coluna do ESP32 mede apenas a espera interna da recepção do comando à ação, em tempo simulado. Cada cálculo usa um relógio próprio.

**Tabela 2 — Marcas auditáveis do comando e da transição do LED**

| Medição | ID | Comando | Recepção ESP32 (µs) | GPIO aplicado (µs) | Nível GPIO18 |
| --- | --- | --- | ---: | ---: | --- |
| 1 | `11CB8F666DDD:L1` | ON | 11479983 | 13700641 | 0 → 1 |
| 2 | `11CB8F666DDD:L2` | OFF | 14390085 | 16710648 | 1 → 0 |
| 3 | `11CB8F666DDD:L3` | ON | 17418983 | 19719641 | 0 → 1 |
| 4 | `11CB8F666DDD:L4` | OFF | 20408983 | 22737648 | 1 → 0 |
