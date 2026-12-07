"""Statistiques."""

from bisect import bisect_right
from datetime import date, timedelta

from flask import Blueprint, g
from sqlalchemy import String, func, select

from .. import services as svc
from ..constants import (
    EVENT_CONNEXION,
    EVENT_CONSULTATION,
    EVENT_TELECHARGEMENT,
    RESSOURCE_ANIMATION,
    RESSOURCE_OUTIL,
    Statut,
)
from ..db import month_start
from ..models import Animation, EvenementUsage, Media, OutilFacilitateur

bp = Blueprint('stats', __name__)

# Début de l'historique affiché par les courbes (premier mois de l'application).
DEBUT_STATISTIQUES = date(2022, 5, 1)


def usage_stats(dates):
    """Connexions mensuelles et classements des animations et outils les plus consultés/téléchargés."""
    month = month_start(EvenementUsage.date)
    rows = g.db.execute(select(month, func.count()).where(EvenementUsage.type == EVENT_CONNEXION).group_by(month))
    per_month = {str(row[0])[:7]: row[1] for row in rows}
    result = {'connexions': [per_month.get(day.isoformat()[:7], 0) for day in dates]}
    models = {
        RESSOURCE_ANIMATION: (Animation, Animation.titre),
        RESSOURCE_OUTIL: (OutilFacilitateur, OutilFacilitateur.nom),
    }
    for resource, (model, label) in models.items():
        for kind, name in ((EVENT_CONSULTATION, 'consultes'), (EVENT_TELECHARGEMENT, 'telecharges')):
            total = func.count(EvenementUsage.id)
            query = select(model.id, label, total).join(
                EvenementUsage,
                (EvenementUsage.ressource == resource)
                & (EvenementUsage.ressource_id == func.cast(model.id, String(40)))
                & (EvenementUsage.type == kind),
            )
            if resource == RESSOURCE_ANIMATION:
                query = query.where(svc.visible_animations())
            query = query.group_by(model.id, label).order_by(total.desc(), label).limit(10)
            result[f'top_{resource}_{name}'] = [
                {'id': row[0], 'titre': row[1], 'total': row[2]} for row in g.db.execute(query)
            ]
    return result


def cumulative(modified, dates):
    """Nombre d'éléments modifiés au plus tard à chacune des `dates` (dates de modification inconnues ignorées)."""
    ordered = sorted(day for day in modified if day is not None)
    return [bisect_right(ordered, day) for day in dates]


@bp.get('/stats')
def stats():
    dates = []
    day = date.today()
    while day > DEBUT_STATISTIQUES:
        dates.append(day)
        day = day.replace(day=1) - timedelta(days=1)
    dates.reverse()
    anims = g.db.execute(select(Animation.date_modif, Animation.statut).where(svc.visible_animations())).all()
    return {
        'dates': [day.isoformat() for day in dates],
        'y_anim_all': cumulative([row.date_modif for row in anims], dates),
        'y_anim_valid': cumulative([row.date_modif for row in anims if row.statut == Statut.VALIDEE], dates),
        'y_anim_unvalid': cumulative([row.date_modif for row in anims if row.statut != Statut.VALIDEE], dates),
        'y_mat_peda': cumulative(g.db.scalars(select(Media.date_modif)), dates),
        'y_outil': cumulative(g.db.scalars(select(OutilFacilitateur.date_modif)), dates),
        **usage_stats(dates),
    }
