import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score

Path(".cache").mkdir(exist_ok=True)
cities = ["NewYork", "London", "Paris", "Berlin", "Tokyo", "Barcelona"]
fields = (
    "food cafe bars retail culture rail green water relief built streets grid".split()
)
variants = ["base", "small", "large", "north", "south", "east", "west"]


def load_profiles():
    # measure.py assigns city + anchor index IDs and draws the map tiles in that
    # order. Use anchors.csv rather than the incidental order of any input CSV.
    anchors = pd.read_csv("anchors.csv")
    if set(anchors.city) != set(cities) or not (
        anchors.groupby("city").size().reindex(cities) == 24
    ).all():
        raise ValueError("expected 24 anchors in each of the six cities")
    anchors = pd.concat([anchors[anchors.city == c] for c in cities], ignore_index=True)
    anchors["id"] = anchors.city + anchors.groupby("city").cumcount().astype(str)

    data = pd.concat([pd.read_csv("data/" + c + ".csv") for c in cities], ignore_index=True)
    if data.duplicated(["id", "variant"]).any():
        raise ValueError("duplicate profile/variant in input CSVs")
    expected = pd.MultiIndex.from_product([anchors.id, variants], names=["id", "variant"])
    actual = pd.MultiIndex.from_frame(data[["id", "variant"]])
    if len(expected.difference(actual)) or len(actual.difference(expected)):
        raise ValueError("missing or unexpected profile/variant in input CSVs")

    ordered = data.set_index(["id", "variant"]).loc[expected].reset_index()[data.columns]
    identity = anchors.set_index("id").loc[ordered.id].reset_index(drop=True)
    for field in ("city", "name", "lon", "lat"):
        if not np.array_equal(ordered[field].to_numpy(), identity[field].to_numpy()):
            raise ValueError(f"{field} disagrees with anchors.csv")
    values = ordered[fields].to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values[:, :9] < 0).any():
        raise ValueError("non-finite or negative log-transformed profile feature")
    return ordered


raw = load_profiles()
base = raw[raw.variant == "base"].reset_index(drop=True)
print(base.groupby("city")[fields].median().round(1).to_string())
print(
    "height coverage",
    base.groupby("city").heights.sum() / base.groupby("city").buildings.sum(),
)
print("ranges", base[fields].agg(["min", "max"]).round(2).to_string())


def transform(k):
    x = raw[raw.variant == k].reset_index(drop=True)
    assert (x.id == base.id).all()
    y = x[fields].to_numpy(dtype=float)
    y[:, :9] = np.log1p(y[:, :9])
    return y


X = transform("base")


def standard(k):
    x = transform(k)
    ref = x if k in ("small", "large") else X
    scale = ref.std(axis=0)
    flat = (np.ptp(ref, axis=0) == 0) | (scale == 0) | ~np.isfinite(scale)
    if flat.any():
        names = ", ".join(np.asarray(fields)[flat])
        raise ValueError(f"zero variance or invalid scale for {k}: {names}")
    return (x - ref.mean(axis=0)) / scale


Z = standard("base")
w = np.repeat([1 / 18, 1 / 9, 1 / 9], [6, 3, 3])


def distance(a, b, wt=w):
    return cdist(a * np.sqrt(wt), b * np.sqrt(wt))


D = {"base": distance(Z, Z)}
for k in ["small", "large", "north", "south", "east", "west"]:
    a = standard(k)
    D[k] = distance(a, a if k in ("small", "large") else Z)
groups = ["amenities", "geography", "form"]
for i, g in enumerate(groups):
    mask = np.repeat(np.arange(3) == i, [6, 3, 3])
    D[g + "2"] = distance(Z, Z, w * (1 + mask) * 0.75)
    D[g] = distance(Z, Z, w * mask * 3)
w2 = w.copy()
w2[8] = 0
w2[6:8] = 1 / 6
D["noRelief"] = distance(Z, Z, w2)
local = base.groupby("city")[fields].rank(pct=True).to_numpy()
D["relative"] = distance(local, local)
tests = [
    "small",
    "large",
    "north",
    "south",
    "east",
    "west",
    "amenities2",
    "geography2",
    "form2",
    "noRelief",
]
results = []
for i, row in base.iterrows():
    for j, c in enumerate(cities):
        if row.city == c:
            continue
        order = {
            k: np.argsort(v[i, j * 24 : j * 24 + 24], kind="stable") + j * 24
            for k, v in D.items()
        }
        a, b, d = order["base"][:3]
        rank = {k: int(np.where(v == a)[0][0] + 1) for k, v in order.items()}
        dif = (Z[i] - Z[a]) ** 2 * w
        trial = i % 24 < 5 and j == (i // 24 + [4, 2, 1, 5, 3][i % 24]) % 6
        results.append(
            dict(
                review=trial,
                source=row.city,
                origin=row["name"],
                target=c,
                first=base.name[a],
                second=base.name[b],
                third=base.name[d],
                distance=D["base"][i, a],
                gap=D["base"][i, b] - D["base"][i, a],
                wins=sum(rank[k] == 1 for k in tests),
                top3=sum(rank[k] <= 3 for k in tests),
                largest_gap=fields[np.argmax(dif)],
                **{k: base.name[order[k][0]] for k in [*groups, "relative"]},
                **{k + "_rank": rank[k] for k in tests},
                source_id=row.id,
                first_id=base.id[a],
                second_id=base.id[b],
                third_id=base.id[d],
            )
        )
r = pd.DataFrame(results)
subset = r[r.review]
assert len(subset) == 30

for view in [r, subset]:
    print(
        len(view),
        "wins 8+,all,top3 8+,all, relative same, lens same",
        sum(view.wins >= 8),
        sum(view.wins == 10),
        sum(view.top3 >= 8),
        sum(view.top3 == 10),
        sum(view["first"] == view.relative),
        sum(view.amenities == view.form),
    )
    print((view[[k + "_rank" for k in tests]] == 1).mean().round(3).to_dict())
print(
    subset[
        [
            "origin",
            "target",
            "first",
            "second",
            "distance",
            "gap",
            "wins",
            "top3",
            "largest_gap",
        ]
    ]
    .round(2)
    .to_string(index=False)
)
print(r.groupby(["source", "target"])["first"].nunique().unstack())
print(r.groupby(["target", "first"]).size().nlargest(12))
for k in range(3, 9):
    m = KMeans(n_clusters=k, n_init=30, random_state=1).fit(Z * np.sqrt(w))
    ari = []
    for v in ["small", "large", "north", "south", "east", "west"]:
        alt = KMeans(n_clusters=k, n_init=30, random_state=1).fit(
            standard(v) * np.sqrt(w)
        )
        ari.append(adjusted_rand_score(m.labels_, alt.labels_))
    print(
        k,
        "silhouette",
        round(silhouette_score(Z * np.sqrt(w), m.labels_), 3),
        "ARI",
        np.round(ari, 2),
    )


# For a whole-map test, constrain how often a target can appear.
for cap in [1, 2, 3]:
    for (src, dst), part in r.groupby(["source", "target"]):
        i = cities.index(src) * 24
        j = cities.index(dst) * 24
        cost = D["base"][i : i + 24, j : j + 24]
        ii, jj = linear_sum_assignment(cost.repeat(cap, axis=1))
        winners = jj // cap
        r.loc[part.index, f"cap{cap}"] = base.name.iloc[winners + j].to_numpy()
        r.loc[part.index, f"rank{cap}"] = (cost < cost[ii, winners, None]).sum(1) + 1
        r.loc[part.index, f"dist{cap}"] = cost[ii, winners]
    print(
        "cap",
        cap,
        "median distinct",
        r.groupby(["source", "target"])[f"cap{cap}"].nunique().median(),
        "mean distance",
        r[f"dist{cap}"].mean(),
        "mean increase",
        r[f"dist{cap}"].mean() / r.distance.mean() - 1,
        "kept",
        (r[f"rank{cap}"] == 1).sum(),
        "outside3",
        (r[f"rank{cap}"] > 3).sum(),
    )
print(
    "native",
    r.distance.mean(),
    "relative distinct",
    r.groupby(["source", "target"]).relative.nunique().median(),
)
print(
    "NYC → Tokyo",
    r.query("source=='NewYork' and target=='Tokyo'")[
        ["origin", "first", "cap2", "rank2"]
    ].to_string(index=False),
)
print("mean top 1,3", np.mean(r.wins) / 10, np.mean(r.top3) / 10)
# Notes belong to the reviewed pair, even if the row order changes.
notes = json.loads(Path("notes.json").read_text())
for index, row in subset.iterrows():
    key = row.source_id + "/" + row.first_id
    if key not in notes:
        raise ValueError("Recheck the field notes before publishing " + key)
    r.loc[index, "notes"] = notes[key]
site = Path("../../docs/six-cities")
base.to_csv(site / "profiles.csv", index=False)
r.to_csv(".cache/rankings.csv", index=False, float_format="%.5f")
r[r.review].to_csv(".cache/review.csv", index=False, float_format="%.5f")
profiles = base.set_index("id").to_dict("index")
for i, profile in enumerate(profiles.values()):
    profile["tile"] = i % 24
payload = r.drop(
    columns=[f"{kind}{cap}" for kind in ["dist", "rank", "cap"] for cap in [1, 2, 3]]
)
# Keep one record per line so a change to a single search is easy to review.
entries = payload.to_json(
    orient="records", lines=True, force_ascii=False, double_precision=6
).splitlines()
(site / "study.json").write_text(
    '{"profiles":'
    + json.dumps(profiles, ensure_ascii=False, indent=2)
    + ', "runs":[\n'
    + ",\n".join(entries)
    + "\n]}\n"
)
