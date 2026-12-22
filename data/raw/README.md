# Base documentaire

Déposez ici les documents sources validés (PDF, TXT, MD, HTML) : textes réglementaires
BEAC/COBAC, guides consommateurs, FAQ, liste des services bancaires minimum gratuits, etc.

Rangez chaque document dans le dossier de son segment (`assurance/`, `banque_microfinance/`,
`prevoyance_sociale/`, `marche_financier/`, `organismes_paiement/`), avec des sous-dossiers si
besoin. Un texte valable pour tous les segments peut rester ici.

Convention de nommage conseillée : `<institution>_<theme>_<annee>.pdf`
(ex. `cobac_protection-consommateurs_2020.pdf`). Le nom sert de source affichée à l'utilisateur.

Puis lancez : `make sync`. Pour les documents en ligne, voir `data/sources.yaml`.
Remplacer ou supprimer un fichier ici puis relancer `make sync` met l'index à jour.

Ces fichiers ne sont pas versionnés (voir `.gitignore`).
