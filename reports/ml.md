# Graph ML report

All numbers below come from `make ml` on the current snapshot. Embeddings: uniform random
walks (node2vec with p = q = 1) over the knowledge graph of people, institutions, fields and
awards, skip-gram with 64 dimensions.

## 1. Link prediction: missing doctoral advisors

Held out 11,978 of 79,855 advisor→student edges (15%) and
removed them from the graph *before* training embeddings or computing heuristics.

**Against random negatives** (random person pairs):

| method | AUC | AP |
|---|---|---|
| embedding+LR | 0.917 | 0.932 |
| common_neighbours | 0.891 | 0.885 |
| adamic_adar | 0.894 | 0.893 |

**Against hard negatives** (pairs at the same institution, 15–60 years apart in age, who are
*not* advisor and student). This is the realistic setting:

| method | AUC | AP |
|---|---|---|
| embedding+LR | 0.797 | 0.860 |
| common_neighbours | 0.366 | 0.552 |
| adamic_adar | 0.181 | 0.474 |

### Top predictions (full list of 50 in `data/processed/advisor_predictions.parquet` and the web app)

Candidates: a roster mathematician with no recorded advisor, and someone 15–60 years older who
worked at an institution where they studied, sharing at least one field.

| advisor_name          | student_name          |   score |   age_gap | evidence                                                               |
|:----------------------|:----------------------|--------:|----------:|:-----------------------------------------------------------------------|
| Vera T. Sós           | György Elekes         |   0.993 |        19 | Eötvös Loránd University · number theory, combinatorics                |
| Vera T. Sós           | Zsolt Baranyai        |   0.987 |        18 | Eötvös Loránd University · combinatorics                               |
| Azaria Paz            | Yehuda Afek           |   0.985 |        21 | Technion – Israel Institute of Technology · computer science           |
| Erasmus Reinhold      | Johannes Praetorius   |   0.984 |        26 | University of Wittenberg · astronomy                                   |
| Robert Woodhouse      | George Peacock        |   0.982 |        18 | University of Cambridge · mathematical analysis                        |
| Robert Woodhouse      | Edward Bromhead       |   0.979 |        16 | Gonville and Caius College · mathematical analysis                     |
| Oiva Ketonen          | Ilkka Niiniluoto      |   0.954 |        33 | University of Helsinki · philosophy                                    |
| Christian Dopplerr    | Karl Jelinek          |   0.953 |        19 | University of Vienna · astronomy                                       |
| Helge von Koch        | Hans Riesel           |   0.952 |        59 | Stockholm University · number theory                                   |
| Isaak Kikoin          | German Goncharov      |   0.950 |        20 | Lomonosov Moscow State University · physics                            |
| Sōichi Kakeya         | Mitio Nagumo          |   0.949 |        19 | University of Tokyo · mathematics                                      |
| Gyula O. H. Katona    | Tamás Szőnyi          |   0.947 |        16 | Eötvös Loránd University · combinatorics                               |
| Alexander Vasin       | Aleksey Ismailov      |   0.947 |        15 | MSU Faculty of Computational Mathematics and Cybernetics · mathematics |
| Tamilla Nasirova      | Vaqif Quliyev         |   0.946 |        21 | Baku State University · mathematics                                    |
| Georg Gottlob Richter | Georg Christian Oeder |   0.946 |        34 | University of Göttingen · physician                                    |

These are **hypotheses to check**, not facts: several will be colleagues or examiners rather than
advisors.

## 2. Field classification for people without P101

3,119 labelled people, 12 most common *specific* fields
(the generic "mathematics", 70% of all labels, is excluded), stratified 5-fold CV. Embeddings for
this task are trained **without** field edges, and a person's own fields are never a feature.

| features | macro F1 | accuracy |
|---|---|---|
| majority class | 0.022 | 0.155 |
| embeddings | 0.320 | 0.349 |
| neighbour fields | 0.414 | 0.437 |
| combined | 0.430 | 0.448 |

Predictions written for 6,302 people with no field (combined model).

| field                 |   f1 |   precision |   recall |   support |
|:----------------------|-----:|------------:|---------:|----------:|
| probability theory    | 0.64 |        0.69 |     0.60 |       215 |
| astronomy             | 0.55 |        0.45 |     0.69 |       317 |
| topology              | 0.51 |        0.49 |     0.52 |       235 |
| number theory         | 0.51 |        0.48 |     0.54 |       483 |
| combinatorics         | 0.50 |        0.53 |     0.47 |       167 |
| algebraic geometry    | 0.47 |        0.57 |     0.41 |       137 |
| physics               | 0.44 |        0.42 |     0.46 |       375 |
| mathematical analysis | 0.40 |        0.39 |     0.42 |       413 |
| applied mathematics   | 0.40 |        0.40 |     0.40 |       196 |
| algebra               | 0.31 |        0.38 |     0.26 |       206 |
| mathematical physics  | 0.29 |        0.37 |     0.24 |        94 |
| geometry              | 0.14 |        0.20 |     0.11 |       281 |

## 3. "Most like X"

Cosine similarity over embeddings, top 10 per roster mathematician (13,174 people).

* Carl Friedrich Gauss → Johann Friedrich Pfaff (0.84), Moritz Abraham Stern (0.84), Johann Tobias Mayer (0.83), Bernhard Friedrich Thibaut (0.82), Georg Christoph Lichtenberg (0.81)
* Emmy Noether → Grete Hermann (0.80), Zeng Jiongzhi (0.79), Werner Weber (0.77), Friedrich Carl Alwin Pockels (0.73), Hans Fitting (0.73)
* Alan Turing → 

## What worked, what didn't

**Worked.**
* Embeddings beat the classic heuristics on the realistic test. Against random pairs every method
  looks good (AUC 0.92 vs. 0.89 for Adamic-Adar), because random pairs rarely share
  anything. Against *hard* negatives (same institution, plausible ages) common neighbours and
  Adamic-Adar fall to AUC 0.37 and 0.18: below chance, since sharing institutions is exactly what
  makes those pairs hard. The embedding model keeps AUC 0.80.
* For fields, the neighbours' fields carry most of the signal (macro F1 0.41); embeddings alone
  reach 0.32 and add a little on top (0.43 combined). Students tend to work in
  their advisor's field, which is the homophily the graph encodes.

**Didn't, or needs care.**
* The first version of the classifier included the generic label "mathematics"; with 70% of labels
  in one uninformative class it scored below the majority baseline. Dropping it was the fix.
* Broad fields (geometry, algebra, mathematical physics) stay hard: they overlap with everything
  and the labels are inconsistent across Wikidata editors.
* Predicted advisors are often plausible *colleagues* (same department, right age gap, same field).
  The model cannot tell an advisor from a mentor or examiner, so predictions are shown as hypotheses
  with their evidence and are never merged into the data.
* Uniform random walks (p = q = 1) were used for speed; tuned node2vec p/q or GraphSAGE might add
  a few points but were not tried.
