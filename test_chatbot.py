def test_import():
    from app import app
    assert app is not None

def test_document_vide():
    document = ""
    assert len(document) == 0

def test_historique_vide():
    historique = []
    assert len(historique) == 0