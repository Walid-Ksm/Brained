# Démonstration PFA · NeuroScan

## Préparation

Le modèle nnU-Net 3D entraîné sur Kaggle est disponible localement avec les masques calculés des 48 cas réservés. Les poids et les images restent dans `data/`. Préparer une instance isolée avec ses propres comptes Keycloak, patients, examens et résultats pré-calculés.

Si les masques locaux ont été déplacés, les régénérer avec la commande de comparaison de nnU-Net dans le README. Le script utilise les prédictions et leurs fichiers de provenance présents dans `data/nnunet-comparison/`.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/demo.ps1
npm.cmd --prefix frontend run dev -w @brained/doctor
npm.cmd --prefix frontend run dev -w @brained/patient
```

Les deux portails utilisent le mot de passe de démonstration `DEMO_PASSWORD` du fichier local `.env`.

- Médecin · `doctor-pfa` · http://127.0.0.1:3100
- Patient · `patient-pfa-061` · http://127.0.0.1:3200

Chaque cas MSD correspond à un dossier de démonstration distinct. Les dates sont illustratives. Le jeu de cas sélectionnés sert à montrer l'interface et les limites des résultats.

| Dossier | Dice tumeur entière / cœur / rehaussement | Usage |
| --- | --- | --- |
| `patient-pfa-173` | 0,957 / 0,924 / 0,956 | Résultat à relire |
| `patient-pfa-061` | 0,954 / 0,964 / 0,912 | Rapport publié et visualiseur patient |
| `patient-pfa-345` | 0,936 / 0,932 / 0,868 | Deuxième exemple publié |
| `patient-pfa-024` | 0,874 / 0,398 / 0,000 | Exemple de limite de segmentation |

Les quatre prédictions de classification centrale sont « gliome », ce qui concorde avec le jeu MSD constitué de gliomes. Ce groupe de démonstration ne mesure pas l'exactitude générale. Les résultats de l'évaluation complète se trouvent dans [les preuves de segmentation](evidence/phase-3/nnunet-comparison/comparison.csv) et [de classification](evidence/block-j-msd.csv).

## Parcours médecin (5 minutes)

1. Se connecter, ouvrir le dossier `patient-pfa-173` et son examen. Le badge indique un résultat pré-calculé MSD.
2. Afficher les trois plans, changer de coupe et activer/désactiver le masque. Expliquer la segmentation, les trois régions, le volume et le diamètre tridimensionnel. Afficher la provenance du modèle.
3. Expliquer que le type prédit est un résultat expérimental et que le score est un logit brut. Relire et approuver le résultat.
4. Ouvrir le rapport, vérifier les mesures, préparer l'explication avec ses sources si Ollama est disponible, puis publier.
5. Ouvrir `patient-pfa-lumiere` et l'évolution. Présenter les trois volumes automatisés à 0, 44 et 56 semaines, en précisant que les dates de démonstration sont illustratives.
6. Si le temps le permet, montrer le cas `patient-pfa-024` pour expliquer la limite du rehaussement prédit.

Une analyse complète du cas public de référence a pris 44,27 s avec le GPU Docker. Pour montrer l'import en direct, sélectionner les quatre fichiers `T1.nii.gz`, `T1CE.nii.gz`, `T2.nii.gz` et `FLAIR.nii.gz` dans `data/demo-upload/BRATS_173/`, puis préciser que le nouvel examen est une copie illustrative. Les mesures pré-calculées permettent de poursuivre si le délai de la nouvelle analyse est trop long.

## Parcours patient (2 minutes)

Se connecter avec `patient-pfa-061`, consulter son examen et son rapport publié. Naviguer dans le visualiseur en lecture seule. Pour montrer l'évolution longitudinale, se connecter avec `patient-pfa-lumiere` et ouvrir la courbe issue des segmentations automatisées.

## En cas de panne

- GPU indisponible · lancer le mode CPU avec `scripts/demo.ps1 -Cpu -NoRag`. Les masques et mesures pré-calculés restent disponibles, et une nouvelle analyse peut prendre plusieurs minutes.
- Ollama indisponible · utiliser le compte rendu déterministe. Les rapports déjà publiés demeurent accessibles.
- Réinitialisation · exécuter `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/demo.ps1 -Reset`. L'ancien projet isolé est arrêté et un nouveau projet, avec volumes distincts, est initialisé. Les données et le journal d'audit précédents sont conservés.

## Limites à annoncer

Prototype pédagogique sur des données publiques anonymisées. nnU-Net a été entraîné sur un fold de 50 époques. Ses moyennes Dice sur les 48 cas réservés sont 0,898, 0,848 et 0,781. Le classifieur reconnaît seulement 17/48 gliomes externes avec la sélection centrale et le recadrage expérimental a donné 11/48. La distance est calculée vers une surface cérébrale dérivée de l'IRM skull-stripped et co-enregistrée. Le diamètre 3D peut être influencé par les composantes isolées. Les volumes LUMIERE sont automatisés. Les explications RAG sont limitées au corpus approuvé.
