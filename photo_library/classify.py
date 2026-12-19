"""Optional local OpenCLIP classifier. Model weights must be obtained intentionally."""
from pathlib import Path

def suggest_visual(library,labels,checkpoint,min_score=.30,batch_size=16):
    from .metadata import norm
    labels=norm(labels)
    if not labels or not 0<=min_score<=1:
        raise ValueError("Informe tags candidatas e limiar entre 0 e 1")
    checkpoint=Path(checkpoint).expanduser().resolve(strict=True)
    if not checkpoint.is_file():
        raise ValueError("Informe o checkpoint local previamente baixado")
    import torch
    import open_clip
    from PIL import Image
    device="cuda" if torch.cuda.is_available() else "cpu"
    model,_,preprocess=open_clip.create_model_and_transforms("ViT-B-32",pretrained=str(checkpoint),device=device)
    model.eval()
    tokenizer=open_clip.get_tokenizer("ViT-B-32")
    with torch.inference_mode():
        text=model.encode_text(tokenizer(labels).to(device))
        text=text/text.norm(dim=-1,keepdim=True)
        with library.connect() as c:
            photos=[dict(r) for r in c.execute("SELECT * FROM photos WHERE status='active'")]
        inserted=0
        for start in range(0,len(photos),batch_size):
            batch=photos[start:start+batch_size]
            inputs=[]
            for p in batch:
                with Image.open(library.cache/p["thumb"]) as im:
                    inputs.append(preprocess(im.convert("RGB")))
            features=model.encode_image(torch.stack(inputs).to(device))
            features=features/features.norm(dim=-1,keepdim=True)
            scores=(features@text.T).cpu().tolist()
            with library.connect(True) as c:
                for p,ss in zip(batch,scores):
                    for label,score in zip(labels,ss):
                        if score>=min_score and label.casefold() not in {t.casefold() for t in library.tag_names(c,p["id"])}:
                            inserted+=c.execute("INSERT OR IGNORE INTO suggestions VALUES(?,?,?,?)",(p["id"],label,score,"openclip-cosine")).rowcount
    return {"created":inserted,"device":device,"model":"ViT-B-32","score":"cosine (not probability)"}
