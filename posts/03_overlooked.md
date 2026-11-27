# Post 3: Who history overlooked

**Hook:** Yurii Mitropolskiy supervised 90 doctoral students and has 227 academic descendants in Wikidata. His English Wikipedia article was read 31 times in the last 60 days.

I scored 14,429 mathematicians two ways:

* **Influence:** how central they are in a knowledge graph built from Wikidata (PageRank, betweenness, and how many academic descendants they have), as a percentile.
* **Attention:** how many people read their English Wikipedia article over the last 60 days.

The two agree only loosely (Spearman ρ = 0.31). The median mathematician got 129 views. Going from the least central to the most central raises expected views by only about 5×.

The most overlooked people sit in the top 5% for influence but get almost no readers:

* Johann Schröder (1925–2007): 22 students, 109 descendants, 13 views
* Dimitrie D. Stancu (1927–2014): 43 students, 117 descendants, 17 views
* Friedrich Wilhelm Schäfke (1922–2010): 20 students, 117 descendants, 18 views
* Rolf Rannacher: 50 students, 107 descendants, 31 views

At the other end, the most-read people in the less central half include Leonardo da Vinci, Ada Lovelace and Lewis Carroll, plus living people who happened to be in the news during the window.

Caveats: 60 days is a short, news-sensitive window, and "influence" here measures what Wikidata records, which favours people whose students were well catalogued. Treat this as a list of people worth reading about, not a verdict on who mattered.

The interactive scatter lets you drag to select any region: [link]

![Fame vs. influence scatter](../reports/figures/fame.png)
