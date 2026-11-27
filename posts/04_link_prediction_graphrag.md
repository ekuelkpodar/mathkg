# Post 4: Predicting missing advisors, and asking the graph questions

**Hook:** On a realistic test, the classic link-prediction heuristics did worse than a coin flip. Graph embeddings did not.

The task: Wikidata is missing many doctoral-advisor links. Can the structure of the graph (people, institutions, fields, awards) recover them?

I held out 11,978 known advisor links and removed them before training anything. Against random pairs of people, every method looks good: embeddings score AUC 0.92, and Adamic-Adar 0.89.

The realistic test is harder: pairs who worked at the same institution, with a plausible age gap, but who were not advisor and student. There, common neighbours drops to AUC 0.37 and Adamic-Adar to 0.18, because sharing an institution is exactly what makes those pairs hard. Node embeddings with a logistic regression keep AUC 0.80.

The model then proposes candidate advisors for mathematicians with none on record, each with its evidence (shared institution, shared field). They are shown as hypotheses, never written back as facts.

The same graph powers a small GraphRAG service: a question is linked to people, institutions and countries, a subgraph is retrieved, and the answer cites the Wikidata items it used.

Code, method and an honest "what didn't work" section: [link]
