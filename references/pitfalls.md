# Field pitfalls

Each of these gave a wrong report on a real phone before it was understood.

1. **Cell change, not handover.** A phone can drop its connection and open a new one on another cell. It looks like a handover, and coming back looks like a ping-pong. Raising the hysteresis would not help. Proof: no handover command, but an RRCConnectionRequest just before the change.
2. **Idle reselection.** After an RRCConnectionRelease the phone moves by itself, by the priorities of SIB3 and SIB5. Those moves do not count in handover KPIs.
3. **Two SIMs, one modem.** One capture mixes the messages of both SIMs. Identity requests, measurement reports and handover commands of the second SIM are easily blamed on the first. Proof: the operator code (PLMN) in the TAU or attach accept. An IMSI from another operator is not enough alone: a roaming or virtual operator looks the same.
4. **BLER of an idle phone.** With no traffic, BLER comes from a few small blocks and can show 20 % on a good link. Judge it only while data flows.
5. **Frozen SINR.** Some phones repeat the last SINR for a long time. If RSRP moves by several dB and SINR does not, leave SINR out.
6. **"No service" written as a level.** Values such as -201 are a marker, not a measurement.
7. **5G not shown is not 5G released.** The screen can go back to 4G while the network still keeps the 5G cell set up. Only the release order in the capture proves that the network removed it.
8. **Speed test that stopped.** If the data stopped during the test, its average says nothing about the cell.
9. **Mobile data switched off by hand** looks like a network cut.
10. **3G level on a 4G scale.** RSCP and RSRP are different quantities: never put them in one average.
11. **Missing neighbours.** Phones report few neighbours. No PCI conflict in the list does not prove a clean plan.
12. **Rows are not independent.** Readings two seconds apart in a parked car are one place, not a hundred.
