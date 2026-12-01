"""The 10 files of the Base de données publique des médicaments (BDPM) and their columns.

Column names follow the official description "Contenu et format des fichiers téléchargeables
dans la BDM" (v5, 13/10/2026). The files have no header line: the order below is the contract.
"""

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOTS_DIR = ROOT / "snapshots"
DATA_DIR = ROOT / "data"
REPORTS_DIR = ROOT / "reports"
TEMPLATES_DIR = ROOT / "templates"

OFFICIAL_BASE_URL = "https://base-donnees-publique.medicaments.gouv.fr/download/file/"

# Reference version kept in the repository (downloaded on 01/12/2026, database of 20/11/2026).
REFERENCE_SNAPSHOT = "2026-11"


@dataclass(frozen=True)
class SourceFile:
    table: str  # table name in PostgreSQL
    file: str  # official file name
    columns: tuple[str, ...]
    description: str

    @property
    def url(self) -> str:
        return OFFICIAL_BASE_URL + self.file


FILES = (
    SourceFile(
        "specialites",
        "CIS_bdpm.txt",
        ("cis", "denomination", "forme_pharmaceutique", "voies_administration", "statut_amm",
         "type_procedure_amm", "etat_commercialisation", "date_amm", "statut_bdm",
         "numero_autorisation_europeenne", "titulaires", "surveillance_renforcee"),
        "Medicines (one row per CIS code)",
    ),
    SourceFile(
        "presentations",
        "CIS_CIP_bdpm.txt",
        ("cis", "cip7", "libelle_presentation", "statut_presentation", "etat_commercialisation",
         "date_declaration_commercialisation", "cip13", "agrement_collectivites", "taux_remboursement",
         "prix_medicament", "prix_public", "honoraires_dispensation", "indications_remboursement"),
        "Boxes of medicines, with prices and reimbursement rates",
    ),
    SourceFile(
        "compositions",
        "CIS_COMPO_bdpm.txt",
        ("cis", "element_pharmaceutique", "code_substance", "denomination_substance", "dosage",
         "reference_dosage", "nature_composant", "numero_liaison"),
        "Active substances of each medicine",
    ),
    SourceFile(
        "avis_smr",
        "CIS_HAS_SMR_bdpm.txt",
        ("cis", "code_dossier_has", "motif_evaluation", "date_avis", "valeur_smr", "libelle_smr"),
        "HAS opinions on the actual medical benefit (SMR)",
    ),
    SourceFile(
        "avis_asmr",
        "CIS_HAS_ASMR_bdpm.txt",
        ("cis", "code_dossier_has", "motif_evaluation", "date_avis", "valeur_asmr", "libelle_asmr"),
        "HAS opinions on the improvement of medical benefit (ASMR)",
    ),
    SourceFile(
        "liens_avis_ct",
        "HAS_LiensPageCT_bdpm.txt",
        ("code_dossier_has", "lien"),
        "Links to the full opinions of the HAS Transparency Committee",
    ),
    SourceFile(
        "groupes_generiques",
        "CIS_GENER_bdpm.txt",
        ("id_groupe", "libelle_groupe", "cis", "type_generique", "numero_tri"),
        "Generic groups (originator and generics)",
    ),
    SourceFile(
        "conditions_prescription",
        "CIS_CPD_bdpm.txt",
        ("cis", "condition"),
        "Prescription and dispensing conditions",
    ),
    SourceFile(
        "disponibilite",
        "CIS_CIP_Dispo_Spec.txt",
        ("cis", "cip13", "code_statut", "libelle_statut", "date_debut", "date_mise_a_jour",
         "date_remise_disposition", "lien"),
        "Shortages and supply tensions published by the ANSM",
    ),
    SourceFile(
        "mitm",
        "CIS_MITM.txt",
        ("cis", "code_atc", "denomination", "titulaire", "exploitant", "date_publication", "lien"),
        "Medicines of major therapeutic interest",
    ),
)  # fmt: skip

BY_TABLE = {f.table: f for f in FILES}

# SHA-256 of each file of the reference snapshot: the tests always run on exactly these bytes.
REFERENCE_SHA256 = {
    "CIS_CIP_Dispo_Spec.txt": "94872ccb74e05c24f14c801bfc6598ac801d71fd85ea11bdd68719e554348ecf",
    "CIS_CIP_bdpm.txt": "66184bbdddd24741217a20b5463ea8d347215f1e4749d220b5b979e082ebe903",
    "CIS_COMPO_bdpm.txt": "18c2eb506602946b8a5010fd56a5339e6571ba8f76480b62dc751dd26c150716",
    "CIS_CPD_bdpm.txt": "80fbf7298bc42681e32129980fc31b95f508d6f10b023f930836ecadb42ac8d0",
    "CIS_GENER_bdpm.txt": "bdcc5d710279f56d6a28af86168e583387f4bd42462a1a706354a455422d1aa7",
    "CIS_HAS_ASMR_bdpm.txt": "c5f651561dedb325317a559b5f5934407c62776adb429e318fa7494954cce1bc",
    "CIS_HAS_SMR_bdpm.txt": "78e59667a1ff8ba899838e6498426a9dea537b99b88c74afbe6b29a8d4d7118d",
    "CIS_MITM.txt": "300f24c39e84466c617eedce9edfd491870259fd5abd2092b3f8296a3b6245fa",
    "CIS_bdpm.txt": "97dcd8fc406e1c0bfb969cad6f66bda489eeede1c9910e2813dd65e1ab71d752",
    "HAS_LiensPageCT_bdpm.txt": "37126c9dbfa5442c740677005d7a8ed4c6b772e65aa4473fb59bcf113a135df4",
}
