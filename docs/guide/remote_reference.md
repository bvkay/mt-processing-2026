# What remote-reference MT processing does

A primer for a student who has not processed magnetotelluric (MT) data. Numbers in square brackets point
to the list at the end.

## What is measured and what is wanted

- The Earth's magnetic field changes all the time, driven from far above the ground. These changes push
  electric currents through the rock, and the currents make an electric field at the surface [2].
- A recorder at each site logs two horizontal electric channels (Ex, Ey, from pairs of electrodes in the
  ground) and two or three magnetic channels (Bx, By, and often Bz).
- The wanted result is how the electric field answers the magnetic field at each period of change: the
  impedance (Z). From Z come the apparent resistivity and the phase, plotted against period [1].
- Slow changes reach deeper than fast ones: the depth reached (the skin depth) grows with the period and
  with the resistivity of the rock [2]. A curve from 0.01 s to 1000 s reads from shallow to deep.

## Windows and spectra

- The record is cut into short windows that overlap, and each window is turned into its frequency content
  (a Fourier transform). Each period is then estimated from many windows at once [4].
- Long periods need long windows. The record is smoothed and resampled to a lower rate (decimation) and cut
  again, level by level, so the longer periods get longer windows [5].
- More windows mean more samples of the same relation between E and B, and smaller error bars.

## Why noise in the local magnetic field pulls the answer down

- The single-site estimate divides by the power of the local magnetic record. Noise in that record adds
  power that the electric field does not follow, so the impedance and the apparent resistivity come out
  too small (biased downward) [6].
- In the field data of [6], this bias near 10 s period reached more than a factor of 100 where the
  measured and predicted electric fields had a coherence as low as 0.1.
- The natural signal stands least far above the noise (low signal-to-noise ratio) at periods of about
  1 to 10 s: the "dead band" [3, 4]. There the noise takes its largest share and the bias is worst.
  At periods shorter than about 1 s most of the natural signal comes from distant lightning [7].

## What a remote reference is

- A second site records the magnetic field at the same time, far enough away that its noise has nothing to
  do with the noise at the local site: the remote reference [6]. In [6] the two sites were 4.8 km apart.
- Instead of multiplying the local magnetic record by itself, the method multiplies by the remote magnetic
  record and averages over the windows [6]. The natural field is in both records and adds up; each site's
  own noise has no partner at the other site and averages away.
- The result is an impedance not biased by noise, as long as the noises at the two sites are unrelated [6].

![Two sites see the same natural field; each has its own noise](figures/walkthrough/remote_reference.png)

*The natural field (blue) reaches both sites; each record adds its own, unrelated noise (red, orange).
Only what the two magnetic records share survives the averaging. Synthetic traces.*

- Without a remote, a curve drops at short periods: the electric signal stays above its own noise, but
  the magnetic signal sinks under the noise of the coil, so E divided by B comes out too small (the
  downward bias above). Where it happens depends on the sensor and on the natural signal: in the dead
  band, and wherever else the magnetic signal is weak.

![Without a remote the apparent resistivity drops where the coil noise wins](figures/walkthrough/remote_reference_bias.png)

*Synthetic curves, a uniform 100 ohm m earth. Shaded: the magnetic signal is under the coil noise.*

## What a remote reference cannot do

- **Noise that is the same at both sites.** A DC electric railway in California swamps the natural signal
  up to several tens of kilometres from the tracks, and robust remote-reference processing did not mend
  the results near it [4]. Noise that is related over the distance between the sites is not removed
  [6]. Place the remote far from large noise sources, not only far from the local site.
- **Too little data.** The bias goes, the scatter stays. Few quiet windows give large error bars, most of
  all in the dead band.
- **A clock that drifts.** The method pairs the same moments at both sites. A small, fixed offset of the
  remote clock cancels out; an offset that changes through the record, or one that is large next to the
  window length, weakens the link between the two records, first at the short periods. Check the
  timing of both recorders before processing.

## Choosing and checking a remote

- The workbench pairs the records by their time stamps (from each recorder's GPS) and processes only
  the time both recorded: choose the remote that covers as much of the local's time as possible.
  For a LEMI-423 pair, `scripts/timing_qc.py` compares the two clocks before ingest.
- Look at the two magnetic records together before trusting a pair: Spectra draws the remote's coil in
  grey, and Coherence shows Bx-rBx and By-rBy. Time Series shows one site at a time.

## What robust estimation adds

- Plain least squares lets a few windows that do not fit (a burst of noise, a spike) pull the whole
  answer. Robust estimation finds such windows and gives them less weight, with no hand selection [5].
- Aurora, the program behind the Process tab, is a Python version of Egbert's EMTF code. It makes robust
  single-site and remote-reference estimates from time series held in MTH5 files [3]. MTH5 is an archive
  format that keeps MT time series and their metadata together [8].

## What coherence tells

- Coherence asks, at one period: when one field moves, does the other move with it? It runs from 0
  (never together) to 1 (always together), whatever the size of the movements.
- Local E against local B: high means the electric field follows the magnetic field; low means noise in
  at least one of them, and in [6] the largest bias came where coherence was lowest.
- Remote B against local B: high means the remote sees the same natural field, which a reference needs.
- Near 1, expect a smooth curve with small error bars; where it sags (often 1 to 10 s), expect jumpy
  apparent resistivity and phase with large error bars, and note those periods. Some coherence comes
  by chance between unrelated records, more so from few windows.
- The Coherence tab draws it against time, one line per band of period, pairs with the remote on the right.
- High coherence is not proof of good data: noise shared by two channels, such as a power line seen by
  both, is coherent too.

## What an EDI holds

- A run writes an EDI: a text file with, for each period, the four impedance elements (Zxx, Zxy, Zyx,
  Zyy) and their variances, the tipper when Bz was recorded, and a header with the site name, position and
  dates. Aurora exports its results to this format [3]; modelling and plotting programs read it.

## Why the phase sits in the first and third quadrant

- From the physics of induction (causality), the xy phase lies between 0 and 90 degrees (first quadrant)
  and the yx phase between 180 and 270 degrees, shown as -180 to -90 (third quadrant) [9].
- A mode out of its quadrant usually points to a layout or wiring fault: a reversed electrode line or
  swapped channels (walk-through step 15).
- Strong current channelling or anisotropic rock can push real phases past 90 degrees [9]. Consider that
  only once the layout has been ruled out.

For more depth, a standard textbook covers the physics, the time series processing and the modelling [10].
The steps in the window: [walkthrough.md](walkthrough.md); what each processing setting does:
[run_options.md](run_options.md).

## References

1. Cagniard, L., 1953. Basic theory of the magneto-telluric method of geophysical prospecting.
   Geophysics, 18(3), 605-635. https://doi.org/10.1190/1.1437915
2. Constable, S., 2015. Geomagnetic induction studies. In: Treatise on Geophysics, 2nd edition. Elsevier,
   219-254. https://doi.org/10.1016/B978-0-444-53802-4.00101-9
3. Kappler, K.N., Peacock, J.R., Egbert, G.D., Frassetto, A., Heagy, L., Kelbert, A., Keyson, L.,
   Oldenburg, D., Ronan, T., Sweet, J., 2024. Aurora: An open-source Python implementation of the EMTF
   package for magnetotelluric data processing using MTH5 and mt_metadata. Journal of Open Source
   Software, 9(100), 6832. https://doi.org/10.21105/joss.06832
4. Egbert, G.D., 1997. Robust multiple-station magnetotelluric data processing. Geophysical Journal
   International, 130(2), 475-496. https://doi.org/10.1111/j.1365-246X.1997.tb05663.x
5. Egbert, G.D., Booker, J.R., 1986. Robust estimation of geomagnetic transfer functions. Geophysical
   Journal International, 87(1), 173-194. https://doi.org/10.1111/j.1365-246X.1986.tb04552.x
6. Gamble, T.D., Goubau, W.M., Clarke, J., 1979. Magnetotellurics with a remote magnetic reference.
   Geophysics, 44(1), 53-68. https://doi.org/10.1190/1.1440923
7. Garcia, X., Jones, A.G., 2002. Atmospheric sources for audio-magnetotelluric (AMT) sounding.
   Geophysics, 67(2), 448-458. https://doi.org/10.1190/1.1468604
8. Peacock, J., Kappler, K., Heagy, L., Ronan, T., Kelbert, A., Frassetto, A., 2022. MTH5: An archive and
   exchangeable data format for magnetotelluric time series data. Computers & Geosciences, 162, 105102.
   https://doi.org/10.1016/j.cageo.2022.105102
9. Heise, W., Pous, J., 2003. Anomalous phases exceeding 90° in magnetotellurics: anisotropic model
   studies and a field example. Geophysical Journal International, 155(1), 308-318.
   https://doi.org/10.1046/j.1365-246X.2003.02050.x
10. Chave, A.D., Jones, A.G. (Eds.), 2012. The Magnetotelluric Method: Theory and Practice. Cambridge
    University Press. https://doi.org/10.1017/CBO9781139020138
