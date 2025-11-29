from flask_wtf import FlaskForm
from wtforms import (
    StringField, TextAreaField, PasswordField, SelectField, IntegerField,
    DateField, FloatField, BooleanField, SubmitField, RadioField
)
from wtforms.validators import DataRequired, Email, Length, EqualTo, NumberRange, Optional
from flask_wtf.file import FileField, FileAllowed

# Fonction de coersion sécurisée pour gérer les valeurs vides
def coerce_int_or_none(value):
    if value is None or value == '':
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


class LoginForm(FlaskForm):
    username = StringField('Nom d’utilisateur', validators=[DataRequired()])
    password = PasswordField('Mot de passe', validators=[DataRequired()])
    remember_me = BooleanField('Se souvenir de moi')
    submit = SubmitField('Se connecter')

class UserForm(FlaskForm):
    username = StringField("Nom d'utilisateur", validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    role = SelectField('Rôle', choices=[
        ('utilisateur', 'Utilisateur'),
        ('referent', 'Référent'),
        ('directeur', 'Directeur'),
        ('admin', 'Administrateur')
    ])
    department = StringField('Département')
    is_active = BooleanField('Actif')
    submit = SubmitField('Enregistrer')

class DirectionForm(FlaskForm):
    nom = StringField('Nom de la direction', validators=[DataRequired()])
    description = TextAreaField('Description')
    responsable_id = SelectField('Responsable', coerce=coerce_int_or_none, validators=[Optional()])
    submit = SubmitField('Créer la direction')

class ServiceForm(FlaskForm):
    nom = StringField('Nom du service', validators=[DataRequired()])
    description = TextAreaField('Description')
    direction_id = SelectField('Direction', coerce=coerce_int_or_none, validators=[DataRequired()])
    responsable_id = SelectField('Responsable', coerce=coerce_int_or_none, validators=[Optional()])
    submit = SubmitField('Créer le service')

class CartographieForm(FlaskForm):
    nom = StringField('Nom de la cartographie', validators=[DataRequired()])
    description = TextAreaField('Description')
    direction_id = SelectField('Direction', coerce=coerce_int_or_none, validators=[Optional()])
    service_id = SelectField('Service', coerce=coerce_int_or_none, validators=[Optional()])
    type_cartographie = RadioField('Type de cartographie', 
                                  choices=[('direction', 'Par Direction'), ('service', 'Par Service')],
                                  default='direction')
    submit = SubmitField('Créer la cartographie')

class RisqueForm(FlaskForm):
    intitule = StringField('Intitulé du risque', validators=[DataRequired()])
    description = TextAreaField('Description', validators=[DataRequired()])
    processus_concerne = StringField('Processus concerné')
    categorie = SelectField('Catégorie', choices=[
        ('', 'Sélectionnez une catégorie'),
        ('operationnel', 'Opérationnel'),
        ('financier', 'Financier'),
        ('juridique', 'Juridique'),
        ('compliance', 'Compliance'),
        ('reputation', 'Répuration'),
        ('strategique', 'Stratégique'),
        ('technologique', 'Technologique'),
        ('humain', 'Ressources Humaines'),
        ('environnemental', 'Environnemental')
    ], validators=[DataRequired()])
    type_risque = SelectField('Type de risque', choices=[
        ('', 'Sélectionnez un type'),
        ('inne', 'Inné'),
        ('residuel', 'Résiduel'),
        ('speculatif', 'Spéculatif')
    ], validators=[DataRequired()])
    cause_racine = TextAreaField('Cause racine')
    consequences = TextAreaField('Conséquences')
    submit = SubmitField('Créer le risque')

class EvaluationForm(FlaskForm):
    impact = SelectField('Impact', choices=[
        (0, 'Sélectionnez un niveau'),
        (1, '1 - Négligeable'),
        (2, '2 - Mineur'),
        (3, '3 - Modéré'),
        (4, '4 - Important'),
        (5, '5 - Critique')
    ], coerce=int, validators=[DataRequired()])
    probabilite = SelectField('Probabilité', choices=[
        (0, 'Sélectionnez un niveau'),
        (1, '1 - Très rare'),
        (2, '2 - Rare'),
        (3, '3 - Possible'),
        (4, '4 - Probable'),
        (5, '5 - Très probable')
    ], coerce=int, validators=[DataRequired()])
    niveau_maitrise = SelectField('Niveau de maîtrise', choices=[
        (0, 'Sélectionnez un niveau'),
        (1, '1 - Insuffisant'),
        (2, '2 - Partiel'),
        (3, '3 - Adéquat'),
        (4, '4 - Bon'),
        (5, '5 - Excellent')
    ], coerce=int, validators=[DataRequired()])
    commentaire = TextAreaField('Commentaire')
    submit = SubmitField('Enregistrer l\'évaluation')

class KRIForm(FlaskForm):
    nom = StringField('Nom du KRI', validators=[DataRequired()])
    description = TextAreaField('Description')
    formule_calcul = StringField('Formule de calcul')
    unite_mesure = StringField('Unité de mesure')
    seuil_alerte = FloatField("Seuil d'alerte")
    seuil_critique = FloatField('Seuil critique')
    frequence_mesure = SelectField('Fréquence de mesure', choices=[
        ('quotidien', 'Quotidien'),
        ('hebdomadaire', 'Hebdomadaire'),
        ('mensuel', 'Mensuel'),
        ('trimestriel', 'Trimestriel'),
        ('annuel', 'Annuel')
    ])
    responsable_mesure_id = SelectField('Responsable de mesure', coerce=coerce_int_or_none, validators=[Optional()])
    submit = SubmitField('Créer le KRI')

class ProcessusForm(FlaskForm):
    nom = StringField('Nom du processus', validators=[DataRequired()])
    description = TextAreaField('Description')
    direction_id = SelectField('Direction', coerce=coerce_int_or_none, validators=[Optional()])
    service_id = SelectField('Service', coerce=coerce_int_or_none, validators=[Optional()])
    responsable_id = SelectField('Responsable', coerce=coerce_int_or_none, validators=[Optional()])
    version = StringField('Version')
    statut = SelectField('Statut', choices=[
        ('actif', 'Actif'),
        ('inactif', 'Inactif'),
        ('archive', 'Archivé')
    ])
    submit = SubmitField('Créer le processus')

class VeilleReglementaireForm(FlaskForm):
    titre = StringField('Titre', validators=[DataRequired()])
    description = TextAreaField('Description', validators=[DataRequired()])
    reference = StringField('Référence')
    type_reglementation = SelectField('Type de réglementation', choices=[
        ('nationale', 'Nationale'),
        ('europeenne', 'Européenne'),
        ('internationale', 'Internationale'),
        ('sectorielle', 'Sectorielle')
    ])
    organisme_emetteur = StringField('Organisme émetteur')
    date_publication = DateField('Date de publication')
    date_application = DateField("Date d'application")
    statut = SelectField('Statut', choices=[
        ('en_vigueur', 'En vigueur'),
        ('abroge', 'Abrogé'),
        ('modifie', 'Modifié'),
        ('projet', 'Projet')
    ])
    impact_estime = SelectField('Impact estimé', choices=[
        ('faible', 'Faible'),
        ('moyen', 'Moyen'),
        ('eleve', 'Élevé')
    ])
    submit = SubmitField('Ajouter la veille')


class VeilleReglementaireForm(FlaskForm):
    titre = StringField('Titre', validators=[DataRequired()])
    description = TextAreaField('Description')
    reference = StringField('Référence')
    type_reglementation = SelectField('Type', choices=[
        ('', 'Sélectionnez un type'),
        ('loi', 'Loi'),
        ('decret', 'Décret'),
        ('arrete', 'Arrêté'),
        ('norme', 'Norme'),
        ('directive', 'Directive'),
        ('autre', 'Autre')
    ], validators=[DataRequired()])
    organisme_emetteur = StringField('Organisme émetteur')
    date_publication = DateField('Date de publication')
    date_application = DateField('Date d\'application')
    statut = SelectField('Statut', choices=[
        ('', 'Sélectionnez un statut'),
        ('projet', 'Projet'),
        ('en_vigueur', 'En vigueur'),
        ('abroge', 'Abrogé'),
        ('modifie', 'Modifié')
    ], validators=[DataRequired()])
    impact_estime = SelectField('Impact estimé', choices=[
        ('', 'Sélectionnez un impact'),
        ('faible', 'Faible'),
        ('moyen', 'Moyen'),
        ('eleve', 'Élevé')
    ])
    submit = SubmitField('Enregistrer')

class ProcessusForm(FlaskForm):
    nom = StringField('Nom du processus', validators=[DataRequired()])
    description = TextAreaField('Description')
    direction_id = SelectField('Direction', coerce=int)
    service_id = SelectField('Service', coerce=int)
    responsable_id = SelectField('Responsable', coerce=int)
    version = StringField('Version')
    statut = SelectField('Statut', choices=[
        ('', 'Sélectionnez un statut'),
        ('actif', 'Actif'),
        ('developpement', 'En développement'),
        ('inactif', 'Inactif'),
        ('archive', 'Archivé')
    ], validators=[DataRequired()])
    submit = SubmitField('Enregistrer')

# ============================================================================
# FORMULAIRES COMPLETS POUR AUDIT
# ============================================================================
# forms.py - AJOUTEZ CES FORMULAIRES

class AuditForm(FlaskForm):
    """Formulaire pour créer et modifier des audits"""
    titre = StringField("Titre de l'audit", validators=[DataRequired()])
    description = TextAreaField("Description")
    type_audit = SelectField(
        "Type d'audit",
        choices=[
            ('', 'Sélectionnez un type'),
            ('interne', 'Interne'),
            ('externe', 'Externe'),
            ('qualite', 'Qualité'),
            ('conformite', 'Conformité'),
            ('securite', 'Sécurité'),
            ('financier', 'Financier'),
            ('operationnel', 'Opérationnel')
        ],
        validators=[DataRequired()]
    )
    processus_id = SelectField(
        "Processus audité", 
        coerce=coerce_int_or_none, 
        validators=[Optional()]
    )
    responsable_id = SelectField(
        "Responsable", 
        coerce=coerce_int_or_none, 
        validators=[Optional()]
    )
    date_debut_prevue = DateField(
        "Date de début prévue", 
        format='%Y-%m-%d', 
        validators=[Optional()]
    )
    date_fin_prevue = DateField(
        "Date de fin prévue", 
        format='%Y-%m-%d', 
        validators=[Optional()]
    )
    portee = TextAreaField("Portée de l'audit")
    objectifs = TextAreaField("Objectifs")
    criteres = TextAreaField("Critères")
    submit = SubmitField("Créer l'audit")

class RecommandationForm(FlaskForm):
    """Formulaire pour créer des recommandations"""
    description = TextAreaField("Description", validators=[DataRequired()])
    type_recommandation = SelectField(
        "Type de recommandation",
        choices=[
            ('', 'Sélectionnez un type'),
            ('corrective', 'Corrective'),
            ('preventive', 'Préventive'),
            ('amelioration', 'Amélioration')
        ],
        validators=[DataRequired()]
    )
    delai_mise_en_oeuvre = SelectField(
        "Délai de mise en œuvre",
        choices=[
            ('', 'Sélectionnez un délai'),
            ('immediat', 'Immédiat'),
            ('court_terme', 'Court terme (1-3 mois)'),
            ('moyen_terme', 'Moyen terme (3-6 mois)'),
            ('long_terme', 'Long terme (>6 mois)')
        ]
    )
    date_echeance = DateField(
        "Date d'échéance", 
        format='%Y-%m-%d', 
        validators=[Optional()]
    )
    constatation_id = SelectField(
        "Constatation associée", 
        coerce=coerce_int_or_none, 
        validators=[Optional()]
    )
    risque_id = SelectField(
        "Risque associé", 
        coerce=coerce_int_or_none, 
        validators=[Optional()]
    )
    responsable_id = SelectField(
        "Responsable", 
        coerce=coerce_int_or_none, 
        validators=[Optional()]
    )
    submit = SubmitField("Ajouter la recommandation")

class PlanActionForm(FlaskForm):
    """Formulaire pour créer des plans d'action"""
    nom = StringField('Nom du plan', validators=[DataRequired()])
    description = TextAreaField('Description')
    date_debut = DateField('Date de début', format='%Y-%m-%d', validators=[Optional()])
    date_fin_prevue = DateField('Date fin prévue', format='%Y-%m-%d', validators=[Optional()])
    recommandation_id = SelectField(
        'Recommandation associée', 
        coerce=coerce_int_or_none, 
        validators=[Optional()]
    )
    risque_id = SelectField(
        'Risque associé', 
        coerce=coerce_int_or_none, 
        validators=[Optional()]
    )
    responsable_id = SelectField(
        'Responsable', 
        coerce=coerce_int_or_none, 
        validators=[Optional()]
    )
    submit = SubmitField('Créer le plan d\'action')

class EtapePlanActionForm(FlaskForm):
    """Formulaire pour les étapes de plan d'action"""
    description = TextAreaField('Description de l\'étape', validators=[DataRequired()])
    date_echeance = DateField('Date d\'échéance', format='%Y-%m-%d', validators=[Optional()])
    responsable_id = SelectField(
        'Responsable', 
        coerce=coerce_int_or_none, 
        validators=[Optional()]
    )
    submit = SubmitField('Ajouter l\'étape')


class ConstatationForm(FlaskForm):
    description = TextAreaField('Description', validators=[DataRequired()])
    type_constatation = SelectField('Type de constatation', choices=[
        ('', 'Sélectionnez un type'),
        ('conformite', 'Conformité'),
        ('non_conformite', 'Non-conformité'),
        ('observation', 'Observation'),
        ('recommandation', 'Recommandation')
    ], validators=[DataRequired()])
    gravite = SelectField('Gravité', choices=[
        ('mineure', 'Mineure'),
        ('moyenne', 'Moyenne'),
        ('majeure', 'Majeure'),
        ('critique', 'Critique')
    ], default='moyenne')
    processus_concerne = StringField('Processus concerné')
    cause_racine = TextAreaField('Cause racine')
    preuves = TextAreaField('Preuves/Justificatifs')
    risque_id = SelectField('Risque associé', coerce=coerce_int_or_none, validators=[Optional()])
    submit = SubmitField('Ajouter la constatation')


class ActionConformiteForm(FlaskForm):
    description = TextAreaField('Description', validators=[DataRequired()])
    responsable_id = SelectField('Responsable', coerce=coerce_int_or_none, validators=[DataRequired()])
    date_echeance = DateField("Date d'échéance", validators=[DataRequired()])
    statut = SelectField('Statut', choices=[
        ('a_faire', 'À faire'),
        ('en_cours', 'En cours'),
        ('termine', 'Terminé'),
        ('retarde', 'Retardé')
    ])
    commentaire = TextAreaField('Commentaire')
    submit = SubmitField('Ajouter l\'action')
# Ajoutez cette classe dans forms.py après les autres formulaires

class ArchiveRisqueForm(FlaskForm):
    reason = TextAreaField('Motif de l\'archivage', validators=[DataRequired()])
    submit = SubmitField('Archiver le risque')

class SousEtapeForm(FlaskForm):
    nom = StringField('Nom de la sous-étape', validators=[DataRequired()])
    description = TextAreaField('Description')
    ordre = IntegerField('Ordre', validators=[DataRequired(), NumberRange(min=1)])
    responsable_id = SelectField('Responsable', coerce=coerce_int_or_none, validators=[Optional()])
    duree_estimee = StringField('Durée estimée')
    inputs = StringField('Inputs')
    outputs = StringField('Outputs')
    submit = SubmitField('Enregistrer')

class ZoneRisqueForm(FlaskForm):
    nom = StringField('Nom de la zone de risque', validators=[DataRequired()])
    description = TextAreaField('Description du risque')
    type_risque = SelectField('Type de risque', choices=[
        ('', 'Sélectionnez un type'),
        ('transition', 'Risque de Transition'),
        ('validation', 'Risque de Validation'),
        ('communication', 'Risque de Communication'),
        ('delai', 'Risque de Délai'),
        ('qualite', 'Risque de Qualité'),
        ('conformite', 'Risque de Conformité'),
        ('autre', 'Autre Risque')
    ], validators=[DataRequired()])
    niveau_risque = SelectField('Niveau de risque', choices=[
        ('', 'Sélectionnez un niveau'),
        ('faible', 'Faible'),
        ('moyen', 'Moyen'),
        ('eleve', 'Élevé'),
        ('critique', 'Critique')
    ], validators=[DataRequired()])
    impact = TextAreaField('Impact potentiel')
    mesures_controle = TextAreaField('Mesures de contrôle')
    etape_source_id = SelectField('Étape source', coerce=coerce_int_or_none, validators=[DataRequired()])
    etape_cible_id = SelectField('Étape cible', coerce=coerce_int_or_none, validators=[DataRequired()])
    responsable_id = SelectField('Responsable', coerce=coerce_int_or_none, validators=[Optional()])
    submit = SubmitField('Ajouter la zone de risque')

class ControleForm(FlaskForm):
    nom = StringField('Nom du contrôle', validators=[DataRequired()])
    description = TextAreaField('Description')
    type_controle = SelectField('Type de contrôle', choices=[
        ('', 'Sélectionnez un type'),
        ('preventif', 'Contrôle Préventif'),
        ('detectif', 'Contrôle Détectif'),
        ('correctif', 'Contrôle Correctif')
    ], validators=[DataRequired()])
    frequence = SelectField('Fréquence', choices=[
        ('', 'Sélectionnez une fréquence'),
        ('continu', 'Continu'),
        ('quotidien', 'Quotidien'),
        ('hebdomadaire', 'Hebdomadaire'),
        ('mensuel', 'Mensuel'),
        ('trimestriel', 'Trimestriel'),
        ('annuel', 'Annuel'),
        ('ponctuel', 'Ponctuel')
    ])
    etape_id = SelectField('Étape associée', coerce=coerce_int_or_none, validators=[Optional()])
    responsable_id = SelectField('Responsable', coerce=coerce_int_or_none, validators=[Optional()])
    statut = SelectField('Statut', choices=[
        ('actif', 'Actif'),
        ('inactif', 'Inactif'),
        ('en_revision', 'En révision')
    ])
    submit = SubmitField('Ajouter le contrôle')

class EtapeProcessusForm(FlaskForm):
    """Formulaire pour la création et modification d'étapes de processus"""
    nom = StringField('Nom de l\'étape', validators=[DataRequired()])
    description = TextAreaField('Description', validators=[Optional()])
    type_etape = SelectField('Type d\'étape', 
                           choices=[
                               ('action', 'Action'),
                               ('decision', 'Décision'),
                               ('debut', 'Début'),
                               ('fin', 'Fin'),
                               ('risque', 'Risque'),
                               ('controle', 'Contrôle')
                           ],
                           default='action')
    responsable_id = SelectField('Responsable', coerce=int, validators=[Optional()])
    duree_estimee = StringField('Durée estimée', validators=[Optional()])
    inputs = TextAreaField('Inputs', validators=[Optional()])
    outputs = TextAreaField('Outputs', validators=[Optional()])
    position_x = IntegerField('Position X', default=0, validators=[Optional()])
    position_y = IntegerField('Position Y', default=0, validators=[Optional()])
    couleur = StringField('Couleur', default='#007bff', validators=[Optional()])

# ============================================================================
# FORMULAIRES POUR LE MODULE AUDIT
# ============================================================================

class ConfigurationAuditForm(FlaskForm):
    nom_config = StringField('Nom de la configuration', validators=[DataRequired()])
    type_audit = SelectField('Type d\'audit', choices=[
        ('', 'Sélectionnez un type'),
        ('interne', 'Interne'),
        ('externe', 'Externe'), 
        ('qualite', 'Qualité'),
        ('conformite', 'Conformité'),
        ('securite', 'Sécurité'),
        ('financier', 'Financier'),
        ('operationnel', 'Opérationnel')
    ], validators=[DataRequired()])
    duree_standard = IntegerField('Durée standard (jours)', default=30)
    seuil_gravite_min = IntegerField('Seuil de gravité minimum', default=3)
    seuil_gravite_max = IntegerField('Seuil de gravité maximum', default=5)
    submit = SubmitField('Enregistrer')

class TemplateConstatationForm(FlaskForm):
    reference = StringField('Référence', validators=[DataRequired()])
    titre = StringField('Titre', validators=[DataRequired()])
    description = TextAreaField('Description')
    type_constatation = SelectField('Type de constatation', choices=[
        ('', 'Sélectionnez un type'),
        ('conformite', 'Conformité'),
        ('non_conformite', 'Non-conformité'),
        ('observation', 'Observation'),
        ('recommandation', 'Recommandation'),
        ('amelioration', 'Amélioration')
    ], validators=[DataRequired()])
    gravite_defaut = SelectField('Gravité par défaut', choices=[
        ('mineure', 'Mineure'),
        ('moyenne', 'Moyenne'),
        ('majeure', 'Majeure'), 
        ('critique', 'Critique')
    ], default='moyenne')
    processus_concerne = StringField('Processus concerné')
    cause_racine_typique = TextAreaField('Cause racine typique')
    recommandation_standard = TextAreaField('Recommandation standard')
    submit = SubmitField('Créer le template')

# Ajoutez à la fin de votre forms.py

class LogigrammeForm(FlaskForm):
    nom = StringField('Nom de l\'activité', validators=[
        DataRequired(message="Le nom est obligatoire"),
        Length(max=200, message="Le nom ne peut pas dépasser 200 caractères")
    ])
    
    description = TextAreaField('Description', validators=[
        Length(max=500, message="La description ne peut pas dépasser 500 caractères")
    ])
    
    processus_id = SelectField('Processus associé', coerce=int, choices=[])
    
    submit = SubmitField('Créer le Logigramme')
    
    def __init__(self, *args, **kwargs):
        super(LogigrammeForm, self).__init__(*args, **kwargs)
        # Remplir les choix de processus dynamiquement
        from models import Processus
        self.processus_id.choices = [(0, 'Sélectionner un processus')] + [
            (p.id, p.nom) for p in Processus.query.order_by(Processus.nom).all()
        ]
