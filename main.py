import json, math, os


def med(a):
    a = sorted(a)
    n = len(a)
    if n == 0:
        return 0.0
    return a[n // 2] if n % 2 else 0.5 * (a[n // 2 - 1] + a[n // 2])


def solve(ts, vs):
    n = len(ts)
    if n < 4:
        return "insufficient_data", None
    lv = [math.log10(max(v, 1e-12)) for v in vs]
    # --- active readings: split off a low floor cluster at the largest
    # log gap in the lower part of the sorted values, if it is clear.
    order = sorted(range(n), key=lambda i: lv[i])
    sl = [lv[i] for i in order]
    gap_i, gap = -1, 0.0
    for i in range(n - 1):
        g = sl[i + 1] - sl[i]
        if g > gap:
            gap, gap_i = g, i
    act = list(range(n))
    if gap > 0.18 and gap_i + 1 >= 3 and n - gap_i - 1 >= 10:
        thr = 0.5 * (sl[gap_i] + sl[gap_i + 1])
        lo = [i for i in range(n) if lv[i] <= thr]
        hi = [i for i in range(n) if lv[i] > thr]
        # The low cluster is an inactive floor only if it is low in
        # absolute terms (dev floors are all <= ~0.2), it is not a
        # spike (upper cluster bounded in time by low readings on
        # both sides), and a pure low prefix is not a step (its
        # median must be far below the upper median, as in dev-3).
        upper_bounded = (ts[lo[0]] < ts[hi[0]]
                         and ts[lo[-1]] > ts[hi[-1]])
        low_prefix = all(ts[i] < ts[hi[0]] for i in lo)
        ratio = med([vs[i] for i in lo]) / med([vs[i] for i in hi])
        if (max(vs[i] for i in lo) < 0.30 and not upper_bounded
                and not (low_prefix and ratio > 0.10)):
            act = hi
    at = [ts[i] for i in act]
    av = [vs[i] for i in act]
    al = [lv[i] for i in act]
    m = len(act)
    # Rule A
    if m < 15:
        return "insufficient_data", None
    # Rule B (glitches keep their timestamps: use full active list)
    if at[-1] - at[0] < 14.0:
        return "insufficient_data", None
    # --- de-glitch: median filter (window 5) on log values; a reading far
    # from its window median is a glitch and is dropped for detection.
    sm = []
    for i in range(m):
        lo = max(0, i - 2)
        hi = min(m, i + 3)
        sm.append(med(al[lo:hi]))
    keep = [i for i in range(m) if abs(al[i] - sm[i]) <= 0.35]
    if len(keep) < 15:
        keep = list(range(m))
    kt = [at[i] for i in keep]
    kv = [av[i] for i in keep]
    kl = [al[i] for i in keep]
    ks = [sm[i] for i in keep]
    k = len(keep)
    DEP = math.log10(1.20)   # departure threshold
    REF = math.log10(1.12)   # onset refinement threshold
    # --- scan for first sustained departure, on raw de-glitched values
    # (smoothed values smear a step backwards into the pre window).
    # Long windows (20 pre / 10 post) average out recurring operating
    # levels and daily/weekly cycles instead of triggering on one block.
    j = -1
    pre_med = 0.0
    i = 6
    while i < k:
        if k - i < 5:
            break
        pre = kl[max(0, i - 20):i]
        pm = med(pre)
        post = kl[i:i + 10]
        # Two ways to count as a departure: an abrupt jump (first 3
        # readings already 20% above the 20-reading baseline, e.g. a
        # step) or a large sustained rise (10-reading median 35% up,
        # e.g. a gradual rise). A single operating-level block is
        # neither: its short window is not 20% up and its 10-reading
        # median is not 35% up.
        if (med(post) - pm > DEP
                and (med(kl[i:i + 3]) - pm > math.log10(1.15)
                     or med(post) - pm > math.log10(1.35))):
            # persistence: level 10+ readings later still elevated?
            later = kl[i + 10:i + 20]
            if len(later) >= 4 and med(later) - pm < 0.04:
                # restart transient (or return to baseline): skip past it
                i += 5
                continue
            j, pre_med = i, pm
            break
        i += 1
    if j < 0:
        return "no_change", None
    # --- refine onset: the scan trigger can sit up to a post-window
    # early (the window reaches into the change), so take the first
    # pair of consecutive raw readings above the refinement level in
    # [j-2, j+10]; a lone high reading is not an onset.
    onset_idx = j
    for ii in range(max(0, j - 2), min(k - 1, j + 11)):
        if kl[ii] > pre_med + REF and kl[ii + 1] > pre_med + REF:
            onset_idx = ii
            break
    # confirmation counts (active readings, glitches counted)
    pre_n = sum(1 for t in at if t < kt[onset_idx])
    pre_span = (kt[onset_idx] - at[0]) if pre_n else 0.0
    post_idx = [x for x in range(m) if at[x] >= kt[onset_idx]]
    post_n = len(post_idx)
    post_span = (at[-1] - kt[onset_idx]) if post_idx else 0.0
    if pre_n < 6 or pre_span < 10.0:
        return "no_change", None
    # Rule C: tail-only departure, 2-5 elevated readings, <7 days
    base = med(kl[max(0, onset_idx - 15):onset_idx]) if onset_idx else kl[0]
    elev = [x for x in range(onset_idx, k) if kl[x] > base + math.log10(1.15)]
    if post_n < 7 or post_span < 14.0:
        if 2 <= len(elev) <= 5:
            t_pre = kt[onset_idx - 1] if onset_idx > 0 else kt[0]
            mid = 0.5 * (t_pre + kt[elev[0]])
            if at[-1] - mid < 7.0:
                return "insufficient_data", None
        return "insufficient_data", None
    if 2 <= len(elev) <= 5:
        t_pre = kt[onset_idx - 1] if onset_idx > 0 else kt[0]
        mid = 0.5 * (t_pre + kt[elev[0]])
        if at[-1] - mid < 7.0:
            return "insufficient_data", None
    # --- classify post-onset behaviour. Baseline is the scan's 20-reading
    # pre median (a short pre window is inflated by local drift, as in
    # dev-4); the rise-vs-step comparison uses a mid-post window after
    # any ramp has settled, not the ramp itself.
    base = pre_med
    post_l = kl[onset_idx:]
    peak = sorted(post_l)[int(0.9 * (len(post_l) - 1))]
    end = med(kl[-7:])
    midw = kl[onset_idx + 10:onset_idx + 20]
    mid = med(midw) if len(midw) >= 5 else med(
        post_l[:max(1, len(post_l) // 3)])
    rec = (peak - end) / (peak - base) if peak - base > 1e-9 else 0.0
    if peak - base > DEP and rec > 0.45:
        return "spike_recovery", kt[onset_idx]
    if end - base > DEP:
        if end - mid > math.log10(1.15):
            return "sustained_rise", kt[onset_idx]
        return "step_stable", kt[onset_idx]
    if peak - base > DEP and rec > 0.45:
        return "spike_recovery", kt[onset_idx]
    return "no_change", None


def main():
    ind = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    outd = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(outd, exist_ok=True)
    for name in os.listdir(ind):
        if not name.endswith(".in"):
            continue
        with open(os.path.join(ind, name), encoding="utf-8") as f:
            d = json.loads(f.read().strip())
        label, onset = solve(d["timestamps"], d["values"])
        out = {"label": label, "onset_time": onset}
        with open(os.path.join(outd, name[:-3] + ".out"), "w",
                  encoding="utf-8") as f:
            f.write(json.dumps(out) + "\n")


if __name__ == "__main__":
    main()
