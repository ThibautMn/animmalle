// Droits d'affichage lus dans la session renvoyée par le serveur. Ils servent l'ergonomie
// (pas de formulaire vide ni d'appel inutile) : l'API refuse de toute façon les écritures
// non autorisées. Jamais déduits d'une adresse, d'un paramètre ou du sessionStorage.
export const canAdminister = (session) =>
  Boolean(
    session &&
    (session.is_admin === true || session.can_edit_thesaurus === true)
  )
