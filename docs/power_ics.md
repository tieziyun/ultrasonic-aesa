# Power-supply ICs: SPICE models, price and stock

Written for: the designer, to see each power IC's model, price and stock. Links go to the LCSC product pages, which are the JLCPCB parts library (the same parts, with stock and price).

Price: unit price at the BOM quantity for 2 boards, from `scripts/bom.py` (JLCPCB parts index), USD, 2026-11-28. Stock: the same run; check the live LCSC page before ordering.

| # | Part | Function (rail) | Qty | LCSC / JLC link | Unit price | Stock | SPICE model | Model note |
|---|---|---|---|---|---|---|---|---|
| 1 | TPS26600PWPR | 12 V eFuse (input) | 1 | [C544399](https://www.lcsc.com/product-detail/C544399.html) | $1.56 | 5,670 | TI PSpice, encrypted | SLVMBR3; Cadence-encrypted, runs only in TI's PSpice framework. File: `sim/models/vendor/pspice_only/` |
| 2 | TPS54302DDCR | +5V buck | 1 | [C311983](https://www.lcsc.com/product-detail/C311983.html) | $0.25 | 78,509 | TI PSpice, yes | SLVMBL9, unencrypted transient model (2016) |
| 3 | LM2731XMF | VDRV boost, 15.4 V | 1 | [C485804](https://www.lcsc.com/product-detail/C485804.html) | $1.08 | 6,958 | TI PSpice, yes | SNVM883, unencrypted transient model (2014) |
| 4 | TPS61085DGKR | +6V5 boost, 650 kHz | 1 | [C113659](https://www.lcsc.com/product-detail/C113659.html) | $0.61 | 21,859 | TI PSpice, yes | SLIM133, unencrypted transient model (2010) |
| 5 | LMR33630BDDAR | −6V5 inverting buck-boost (a buck wired per TI SNVA856), 1.4 MHz | 1 | [C544370](https://www.lcsc.com/product-detail/C544370.html) | $0.95 | 3,825 | TI PSpice, yes | SNVMBH1, unencrypted transient model for buck and inverting buck-boost (2018); HSOIC pin wrapper `sim/models/lmr33630b_wrap.lib` |
| 6 | LP38798SD-ADJ/NOPB | +5VA LDO (800 mA) | 1 | [C477935](https://www.lcsc.com/product-detail/C477935.html) | $5.08 | 1,098 | TI PSpice, yes | SNOM559, unencrypted transient model (2014) |
| 7 | TPS7A8400ARGRR | +3V3A LDO (3 A) | 1 | [C524802](https://www.lcsc.com/product-detail/C524802.html) | $2.27 | 10,210 | TI PSpice, yes | SBVM574, unencrypted transient model (2016) |
| 8 | TPS7A3301RGWR | −5VA LDO (negative, 1 A) | 1 | [C90082](https://www.lcsc.com/product-detail/C90082.html) | $6.09 | 8,365 | TI PSpice, yes | SBVM665, unencrypted transient model (2011) |
| 9 | TLV75733PDBVR | +3V3 LDO (1 A) | 1 | [C485517](https://www.lcsc.com/product-detail/C485517.html) | $0.20 | 30,066 | TI PSpice, yes | SBVM764, unencrypted transient model (2017) |

Totals: 9 ICs, 9 instances on the board, $18.09 per board. All nine are TI parts, so both power sheets can be simulated in TI's PSpice framework (PSpice for TI), the eFuse included.

TI models: downloaded from `https://www.ti.com/lit/zip/<code>`; the untouched files are in `sim/models/vendor/orig/`, copies with LTspice-readable syntax next to them (`pspice2ltspice.py`, braces only).
