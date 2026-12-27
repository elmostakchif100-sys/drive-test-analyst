# Columns

Names are matched without regard to case. NetMon files work as they are. For another tool use `--map NAME=COLUMN`.

| Name | Meaning | Needed |
|---|---|---|
| time | `YYYY-MM-DD HH:MM:SS`, phone clock | yes |
| rsrp | dBm | yes |
| tech | LTE, NR, 3G, 2G; empty for an event row. No such column: every row is read as LTE | no |
| pci, arfcn | serving cell and its EARFCN | for mobility and PCI |
| rsrq, sinr | dB | no |
| neighbors | `pci:earfcn:rsrp` separated by a vertical bar, serving cell included | for PCI conflicts |
| mcc, mnc | operator of the recorded SIM | to tell two SIMs apart |
| bler, phy | percent; 4G physical rate in Mbps | BLER needs both |
| dl, ul, ping | results of a speed test, on its own row | no |
| susp, held | 1 = the recorder does not trust this SINR | no |
| event | text; the lines `Cell change: [LTE pci=A arfcn=X] -> [LTE pci=B arfcn=Y]` and `Internet back · N s` are read | no |

Tested so far with NetMon recordings only. A file from another tool may need a time format that the script does not know: it then stops and says so.

Capture: GSMTAP pcap with LTE RRC and NAS, UTC time. The clock offset to the CSV is found from the overlap and printed in the report. Check it when the two files overlap only in part.
