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
| embedding+LR | 0.918 | 0.931 |
| common_neighbours | 0.891 | 0.885 |
| adamic_adar | 0.894 | 0.893 |

**Against hard negatives** (pairs at the same institution, 15–60 years apart in age, who are
*not* advisor and student). This is the realistic setting:

| method | AUC | AP |
|---|---|---|
| embedding+LR | 0.804 | 0.865 |
| common_neighbours | 0.366 | 0.552 |
| adamic_adar | 0.181 | 0.474 |

### Top predictions (full list of 50 in `data/processed/advisor_predictions.parquet` and the web app)

Candidates: a roster mathematician with no recorded advisor, and someone 15–60 years older who
worked at an institution where they studied, sharing at least one field.

| advisor_name            | student_name                  |   score |   age_gap | evidence                                                               |
|:------------------------|:------------------------------|--------:|----------:|:-----------------------------------------------------------------------|
| Bartholomaeus Pitiscus  | Andreas Cellarius             |   0.993 |        35 | Heidelberg University · astronomy                                      |
| Vera T. Sós             | Zsolt Baranyai                |   0.990 |        18 | Eötvös Loránd University · combinatorics                               |
| Vera T. Sós             | György Elekes                 |   0.987 |        19 | Eötvös Loránd University · number theory, combinatorics                |
| Robert Woodhouse        | Edward Bromhead               |   0.985 |        16 | Gonville and Caius College · mathematical analysis                     |
| Helge von Koch          | Hans Riesel                   |   0.984 |        59 | Stockholm University · number theory                                   |
| Erasmus Reinhold        | Johannes Praetorius           |   0.984 |        26 | University of Wittenberg · astronomy                                   |
| Johann Friedrich Gmelin | Gottfried Reinhold Treviranus |   0.972 |        28 | University of Göttingen · medicine, zoology                            |
| Robert Woodhouse        | George Peacock                |   0.968 |        18 | University of Cambridge · mathematical analysis                        |
| Karl Jelinek            | Theodor von Oppolzer          |   0.966 |        19 | University of Vienna · astronomy                                       |
| Johannes Rydberg        | Carl Wilhelm Oseen            |   0.963 |        25 | Lund University · physics                                              |
| Ragnar Frisch           | Trygve Haavelmo               |   0.962 |        16 | University of Oslo · econometrics                                      |
| Isaak Kikoin            | German Goncharov              |   0.961 |        20 | Lomonosov Moscow State University · physics                            |
| Alexander Vasin         | Aleksey Ismailov              |   0.958 |        15 | MSU Faculty of Computational Mathematics and Cybernetics · mathematics |
| John Playfair           | James Ivory                   |   0.958 |        17 | University of Edinburgh · mathematics                                  |
| Christian Dopplerr      | Karl Jelinek                  |   0.956 |        19 | University of Vienna · astronomy                                       |

These are **hypotheses to check**, not facts: several will be colleagues or examiners rather than
advisors.

## 2. Field classification for people without P101

3,119 labelled people, 12 most common *specific* fields
(the generic "mathematics", 70% of all labels, is excluded), stratified 5-fold CV. Embeddings for
this task are trained **without** field edges, and a person's own fields are never a feature.

| features | macro F1 | accuracy |
|---|---|---|
| majority class | 0.022 | 0.155 |
| embeddings | 0.326 | 0.349 |
| neighbour fields | 0.414 | 0.437 |
| combined | 0.435 | 0.452 |

Predictions written for 6,302 people with no field (combined model).

| field                 |   f1 |   precision |   recall |   support |
|:----------------------|-----:|------------:|---------:|----------:|
| probability theory    | 0.66 |        0.70 |     0.63 |       215 |
| astronomy             | 0.55 |        0.47 |     0.68 |       317 |
| topology              | 0.54 |        0.53 |     0.54 |       235 |
| number theory         | 0.52 |        0.50 |     0.54 |       483 |
| combinatorics         | 0.49 |        0.52 |     0.46 |       167 |
| algebraic geometry    | 0.46 |        0.50 |     0.42 |       137 |
| physics               | 0.43 |        0.41 |     0.45 |       375 |
| mathematical analysis | 0.40 |        0.39 |     0.42 |       413 |
| applied mathematics   | 0.40 |        0.42 |     0.39 |       196 |
| algebra               | 0.30 |        0.36 |     0.26 |       206 |
| mathematical physics  | 0.28 |        0.33 |     0.24 |        94 |
| geometry              | 0.19 |        0.24 |     0.16 |       281 |

## 3. "Most like X"

Cosine similarity over embeddings, top 10 per roster mathematician (13,174 people).

* Carl Friedrich Gauss → Johann Friedrich Pfaff (0.83), Moritz Abraham Stern (0.83), Johann Franz Encke (0.82), Christian Ludwig Gerling (0.80), Bernhard Riemann (0.80)
* Emmy Noether → Werner Weber (0.80), Zeng Jiongzhi (0.78), Grete Hermann (0.76), Jacob Levitzki (0.73), Hans Fitting (0.73)
* Alan Turing → 

## What worked, what didn't

**Worked.**
* Embeddings beat the classic heuristics on the realistic test. Against random pairs every method
  looks good (AUC 0.92 vs. 0.89 for Adamic-Adar), because random pairs rarely share
  anything. Against *hard* negatives (same institution, plausible ages) common neighbours and
  Adamic-Adar fall to AUC 0.37 and 0.18: below chance, since sharing institutions is exactly what
  makes those pairs hard. The embedding model keeps AUC 0.80.
* For fields, the neighbours' fields carry most of the signal (macro F1 0.41); embeddings alone
  reach 0.33 and add a little on top (0.43 combined). Students tend to work in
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
