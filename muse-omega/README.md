# MUSE Ω — UNX2 Personal Digital Companion

Premier prototype web + extension Chrome Manifest V3 pour l'écosystème NeuraX / UNX2.

## Contenu
- `index.html` : interface web française, avatar stylisé animé en CSS, chat prototype et configuration d'API.
- `extension/` : extension Chrome avec panneau latéral, configuration de l'URL UNX2 et partage volontaire du titre/URL de l'onglet actif.

## Lancer le site
Ouvrir `muse-omega/index.html` dans Chrome. Pour une intégration navigateur/API plus fiable, servir la page via un serveur HTTP local.

## Installer l'extension
1. Ouvrir `chrome://extensions`.
2. Activer le mode développeur.
3. Cliquer « Charger l'extension non empaquetée ».
4. Sélectionner le dossier `muse-omega/extension`.
5. Épingler MUSE Ω puis ouvrir le panneau latéral.
6. Configurer l'URL de l'API UNX2, par exemple `http://localhost:8000`.

## État réel de l'intégration UNX2
Le dépôt UNX2 existant documente FastAPI sur le port 8000, `/health/live`, `/health/ready`, PostgreSQL et Redis. Le présent prototype utilise le health check documenté et réserve `POST /api/muse/chat` comme contrat d'intégration proposé. **Cette route de chat n'est pas déclarée comme existante par la documentation actuellement vérifiée** : elle doit être implémentée ou remplacée par le vrai endpoint du routeur UNX2 avant toute utilisation réelle.

Aucune connexion à GPT, Claude, Gemini, Ollama, Mistral ou DeepSeek n'est présumée. Les fournisseurs doivent être ajoutés au routeur côté serveur. Ne jamais placer de clé secrète dans le HTML ou l'extension.

## Sécurité / limites du prototype
- Pas de lecture automatique du contenu des pages.
- Partage de l'onglet limité au titre et à l'URL via un clic explicite.
- Pas d'exécution d'actions web, d'envoi de formulaires, d'achat ou de publication.
- Les actions externes devront passer par une couche d'approbation humaine et un journal d'audit.
- L'avatar est une maquette visuelle CSS, pas encore un modèle 3D riggé ni un avatar GTA.

## Étapes suivantes
1. Confirmer le contrat API chat et l'authentification UNX2.
2. Ajouter le routeur multi-fournisseurs et les profils de modèles locaux.
3. Remplacer l'avatar CSS par un personnage 3D original (Three.js / React Three Fiber), avec rig, expressions et lip-sync.
4. Ajouter voix STT/TTS, mémoire persistante avec consentement, outils et permissions granulaires.
5. Ajouter tests d'intégration, audit sécurité et déploiement.
