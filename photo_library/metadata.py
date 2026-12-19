"""Portable keyword storage. ExifTool embeds metadata without re-encoding pixels."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

def fromstring(raw):
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    if len(raw) > 8 * 1024 * 1024 or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper() or b"\x00" in raw:
        raise ValueError("XMP não suportado ou inseguro")
    return ET.fromstring(raw)

def parse(path):
    with path.open("rb") as stream:
        return ET.ElementTree(fromstring(stream.read(8 * 1024 * 1024 + 1)))
from PIL import Image

NS = {
    "x": "adobe:ns:meta/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "dc": "http://purl.org/dc/elements/1.1/",
}
for prefix, uri in NS.items():
    ET.register_namespace(prefix, uri)

EMBED = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".heic", ".heif"}

def norm(tags):
    result = {}
    for item in tags:
        tag = str(item).strip()
        if not tag or len(tag) > 120 or any(ord(c) < 32 for c in tag):
            raise ValueError("Tag inválida (1–120 caracteres, sem caracteres de controle)")
        result.setdefault(tag.casefold(), tag)
    return sorted(result.values(), key=str.casefold)

def exiftool():
    return shutil.which("exiftool") or shutil.which("exiftool.exe")

def sidecar(path: Path):
    return path.with_name(path.name + ".xmp")

def subject(root):
    return [n.text for n in root.findall(".//dc:subject/rdf:Bag/rdf:li", NS) if n.text]

def read_tags(path: Path):
    xmp = sidecar(path)
    # A sidecar created by this library is authoritative, even with zero keywords.
    if xmp.exists():
        if xmp.is_symlink():
            raise ValueError("Sidecar simbólico não permitido")
        return norm(subject(parse(xmp).getroot())), "sidecar"
    binary = exiftool()
    if binary:
        proc = subprocess.run([binary, "-j", "-G1", "-XMP-dc:Subject", "-IPTC:Keywords", str(path)],
                              capture_output=True, text=True, encoding="utf-8", timeout=30, check=True)
        obj = json.loads(proc.stdout)[0]
        vals = []
        for key in ("XMP-dc:Subject", "IPTC:Keywords"):
            v = obj.get(key, [])
            vals.extend(v if isinstance(v, list) else [v])
        return norm(vals), "embedded"
    with Image.open(path) as im:
        raw = im.info.get("xmp") or im.info.get("XML:com.adobe.xmp")
        vals = subject(fromstring(raw)) if raw else []
        try:
            from PIL.IptcImagePlugin import getiptcinfo
            kw = (getiptcinfo(im) or {}).get((2, 25), [])
            for v in kw if isinstance(kw, list) else [kw]:
                vals.append(v.decode("utf-8", errors="replace") if isinstance(v, bytes) else str(v))
        except (OSError, AttributeError):
            pass
        return norm(vals), "embedded-readonly" if vals else "none"

def write_sidecar(path, tags, backup_dir):
    dst = sidecar(path)
    if dst.is_symlink():
        raise ValueError("Sidecar simbólico não permitido")
    if dst.exists():
        shutil.copy2(dst, backup_dir / dst.name)
        root = parse(dst).getroot()
    else:
        root = ET.Element("{%s}xmpmeta" % NS["x"])
    rdf = root if root.tag == "{%s}RDF" % NS["rdf"] else root.find(".//rdf:RDF", NS)
    if rdf is None:
        rdf = ET.SubElement(root, "{%s}RDF" % NS["rdf"])
    for desc in rdf.findall("rdf:Description", NS):
        for node in desc.findall("dc:subject", NS):
            desc.remove(node)
    desc = ET.SubElement(rdf, "{%s}Description" % NS["rdf"], {"{%s}about" % NS["rdf"]: ""})
    bag = ET.SubElement(ET.SubElement(desc, "{%s}subject" % NS["dc"]), "{%s}Bag" % NS["rdf"])
    for tag in tags:
        ET.SubElement(bag, "{%s}li" % NS["rdf"]).text = tag
    fd, temp = tempfile.mkstemp(dir=dst.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as out:
            ET.ElementTree(root).write(out, encoding="utf-8", xml_declaration=True)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, dst)
    finally:
        Path(temp).unlink(missing_ok=True)
    return "sidecar"

def write_tags(path: Path, tags, backup_dir: Path):
    tags = norm(tags)
    backup_dir.mkdir(parents=True, exist_ok=False)
    binary = exiftool()
    if not binary or path.suffix.lower() not in EMBED or sidecar(path).exists():
        return write_sidecar(path, tags, backup_dir)
    # Work on a temporary copy and validate tags before replacing the original.
    shutil.copy2(path, backup_dir / path.name)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".photo-library-", suffix=path.suffix)
    os.close(fd)
    temp = Path(tmp)
    try:
        shutil.copy2(path, temp)
        cmd = [binary, "-overwrite_original", "-XMP-dc:Subject="]
        jpeg = path.suffix.lower() in {".jpg", ".jpeg"}
        if jpeg:
            cmd += ["-charset", "IPTC=utf8", "-IPTC:Keywords="]
        for tag in tags:
            cmd += ["-XMP-dc:Subject+=" + tag]
            if jpeg:
                cmd += ["-IPTC:Keywords+=" + tag]
        subprocess.run(cmd + [str(temp)], capture_output=True, check=True, timeout=60)
        actual, _ = read_tags(temp)
        if set(actual) != set(tags):
            raise ValueError("ExifTool não gravou todas as tags; original preservado")
        # Decodability check, without re-encoding.
        with Image.open(temp) as im:
            im.verify()
        os.replace(temp, path)
        return "embedded"
    finally:
        temp.unlink(missing_ok=True)
