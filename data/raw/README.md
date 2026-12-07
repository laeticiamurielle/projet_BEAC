# Base documentaire

Déposez ici les documents sources validés (PDF, TXT, MD, HTML) : textes réglementaires
BEAC/COBAC, guides consommateurs, FAQ, liste des services bancaires minimum gratuits, etc.

Convention de nommage conseillée : `<institution>_<theme>_<annee>.pdf`
(ex. `cobac_protection-consommateurs_2020.pdf`). Le nom sert de source affichée à l'utilisateur.

Puis lancez : `make sync`. Pour les documents en ligne, voir `data/sources.yaml`.
Remplacer ou supprimer un fichier ici puis relancer `make sync` met l'index à jour.

Ces fichiers ne sont pas versionnés (voir `.gitignore`).
