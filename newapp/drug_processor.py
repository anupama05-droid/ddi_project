import pubchempy as pcp
from rdkit import Chem
from rdkit.Chem import Descriptors, Draw
from rdkit.Chem.rdMolDescriptors import CalcMolFormula
import io, base64, requests
from django.core.files.base import ContentFile
from django.conf import settings
from .models import DrugProperty


def analyze_drug(drug_name=None, drug_file=None, other_drug=None):
    """
    Analyze a drug using:
    1️⃣ Drug name (PubChem)
    2️⃣ SMILES text file
    Then compare with another drug using Groq API.
    """
    mol = None
    smiles = None
    name = None
    cid = None

    # 1️⃣ If file uploaded (SMILES)
    if drug_file:
        if not drug_file.name.endswith(('.txt', '.smi')):
            return {'error': 'Uploaded file must be a text file containing SMILES'}
        try:
            content = drug_file.read().decode('utf-8').strip()
            if not content:
                return {'error': 'Uploaded SMILES file is empty'}
            smiles = content
            mol = Chem.MolFromSmiles(smiles)
            if not mol:
                return {'error': 'Invalid SMILES string in uploaded file'}
            name = drug_name or "Uploaded SMILES"
        except Exception as e:
            return {'error': f'Failed to read file: {e}'}

    # 2️⃣ If drug name is provided, fetch from PubChem
    elif drug_name:
        compounds = pcp.get_compounds(drug_name, 'name')
        if not compounds:
            return {'error': f"No compound found for '{drug_name}'."}

        compound = compounds[0]
        smiles = compound.connectivity_smiles
        mol = Chem.MolFromSmiles(smiles)
        if not mol:
            return {'error': "RDKit failed to parse SMILES."}
        name = compound.iupac_name or drug_name
        cid = compound.cid

    else:
        return {'error': 'No input provided'}

    # 3️⃣ Compute properties
    mw = Descriptors.MolWt(mol)
    logp = Descriptors.MolLogP(mol)
    hbd = Descriptors.NumHDonors(mol)
    hba = Descriptors.NumHAcceptors(mol)
    rot_bonds = Descriptors.NumRotatableBonds(mol)
    tpsa = Descriptors.TPSA(mol)
    formula = CalcMolFormula(mol)

    # Generate molecule image
    Chem.rdDepictor.Compute2DCoords(mol)
    img = Draw.MolToImage(mol, size=(400, 300))
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')

    # Save to DB
    new_record, created = DrugProperty.objects.get_or_create(
        name=name,
        defaults={
            'cid': cid,
            'smiles': smiles,
            'mol_weight': mw,
            'logp': logp,
            'h_donors': hbd,
            'h_acceptors': hba,
            'rotatable_bonds': rot_bonds,
            'tpsa': tpsa,
            'formula': formula,
        }
    )
    if created:
        file_name = f"{name.replace(' ', '_')}.png"
        new_record.image_file.save(file_name, ContentFile(buffer.getvalue()), save=True)


    # Final result
    return {
        'name': new_record.name,
        'cid': new_record.cid,
        'smiles': new_record.smiles,
        'mol_weight': f"{new_record.mol_weight:.3f}",
        'logp': f"{new_record.logp:.3f}",
        'h_donors': new_record.h_donors,
        'h_acceptors': new_record.h_acceptors,
        'rotatable_bonds': new_record.rotatable_bonds,
        'tpsa': f"{new_record.tpsa:.2f}",
        'formula': new_record.formula,
        'image_url': new_record.image_file.url,
        'source': 'Uploaded File' if drug_file else 'PubChem'
     
    }
