# Die festen Texte des Assistenten (F17). Sein Name steht in den Einstellungen des Betriebs und
# wird hier eingesetzt. Die Anweisungen für das Sprachmodell kommen mit dem Agenten (AP-4.4) dazu.

DEFAULT_NAME = "Assistent"

# Vorschläge zum Antippen, solange noch nichts gesagt wurde.
EXAMPLES = [
    "2,5 m³ Konstruktionsvollholz verbaut",
    "120 m Dachlatten verbaut",
]


def greeting(name: str) -> str:
    """Die erste Zeile im Chat."""
    who = "Ihr Assistent" if name == DEFAULT_NAME else name
    return f"Hallo, hier ist {who}. Was soll ich notieren?"
