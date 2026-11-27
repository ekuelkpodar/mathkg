"""SPARQL queries that cannot be answered efficiently by the entity API."""

ADVISOR_EDGES = """
SELECT ?student ?advisor ?prop WHERE {{
  {{ ?student wdt:P184 ?advisor . BIND("P184" AS ?prop) }}
  UNION {{ ?advisor wdt:P185 ?student . BIND("P185" AS ?prop) }}
  UNION {{ ?student wdt:P1066 ?advisor . BIND("P1066" AS ?prop) }}
  UNION {{ ?advisor wdt:P802 ?student . BIND("P802" AS ?prop) }}
  FILTER(isIRI(?student) && isIRI(?advisor))
  BIND(xsd:integer(STRAFTER(STR(?student), "Q")) AS ?n)
  FILTER(?n >= {lo} && ?n < {hi})
}}
"""

NAMED_AFTER = """
SELECT ?thing ?person ?label WHERE {{
  ?thing wdt:P138 ?person .
  ?person wdt:P106 wd:{occ} .
  OPTIONAL {{ ?thing rdfs:label ?label FILTER(LANG(?label) = "en") }}
  BIND(xsd:integer(STRAFTER(STR(?person), "Q")) AS ?n)
  FILTER(?n >= {lo} && ?n < {hi})
}}
"""
