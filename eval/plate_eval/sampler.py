"""Pool of usable dishes and the fixed random sample drawn from it."""

import http.client
import random
import urllib.error
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from plate_eval import config, data


def build_pool(
    get: Callable[[str], bytes], head: Callable[[str], int]
) -> tuple[list[str], dict[str, str]]:
    """Return the sorted pool and the excluded dishes with their reason.

    get takes a bucket path and returns its bytes. head takes a bucket path and returns the HTTP
    status.
    """
    ids = sorted(set(get(config.SPLIT_PATH).decode().split()))
    reference = data.parse_reference([get(rel).decode() for rel in config.METADATA_PATHS])
    excluded = {i: "no_reference_energy" for i in ids if i not in reference}
    candidates = [i for i in ids if i in reference]
    with ThreadPoolExecutor(config.HEAD_WORKERS) as executor:
        codes = list(executor.map(lambda i: head(config.image_path(i)), candidates))
    for dish_id, code in zip(candidates, codes, strict=True):
        if code != 200:
            excluded[dish_id] = "no_image" if code == 404 else f"head_status_{code}"
    return [i for i in candidates if i not in excluded], excluded


ImageCheck = tuple[str, int, int]  # sha256, width, height


def image_check(content: Callable[[], bytes]) -> ImageCheck | str:
    """The sha256 and size of a downloaded PNG, or why the image cannot be used."""
    try:
        image = content()
        width, height = data.png_size(image)
    except urllib.error.HTTPError as e:
        return f"download_status_{e.code}"
    except (OSError, http.client.HTTPException) as e:
        return f"download_failed_{type(e).__name__}"
    except ValueError:
        return "not_png"
    return data.sha256(image), width, height


def build_large_pool(
    get: Callable[[str], bytes], head: Callable[[str], int], image: Callable[[str], bytes]
) -> tuple[list[str], dict[str, str], dict[str, ImageCheck], dict[str, int]]:
    """Amendment 6, the pool of L300: dishes of both depth splits with a total energy of at least
    LARGE_MIN_KCAL, not in the sample, whose image answers HEAD with 200 (the protocol's rule)
    and downloads as a PNG. Returns the sorted pool, the excluded dishes with their reason, the
    sha256 and size of each pool image, and the count after each step.

    get and head as for build_pool; image takes a dish id and returns the bytes of its image."""
    ids = sorted({i for rel in config.LARGE_SPLIT_PATHS for i in get(rel).decode().split()})
    reference = data.parse_reference([get(rel).decode() for rel in config.METADATA_PATHS])
    sample = set(read_ids(config.SAMPLE_FILE))
    large = [i for i in ids if i in reference and reference[i] >= config.LARGE_MIN_KCAL]
    candidates = [i for i in large if i not in sample]
    with ThreadPoolExecutor(config.HEAD_WORKERS) as executor:
        codes = list(executor.map(lambda i: head(config.image_path(i)), candidates))
    excluded = {}
    for dish_id, code in zip(candidates, codes, strict=True):
        if code != 200:
            excluded[dish_id] = "no_image" if code == 404 else f"head_status_{code}"
    todo = [i for i in candidates if i not in excluded]
    with ThreadPoolExecutor(config.DOWNLOAD_WORKERS) as executor:
        checks = list(executor.map(lambda i: image_check(lambda: image(i)), todo))
    images = {}
    for dish_id, check in zip(todo, checks, strict=True):
        if isinstance(check, str):
            excluded[dish_id] = check
        else:
            images[dish_id] = check
    counts = {
        "split dishes": len(ids),
        "with a total energy": sum(i in reference for i in ids),
        f"at least {config.LARGE_MIN_KCAL:g} kcal": len(large),
        "of these in the sample": len(large) - len(candidates),
        "candidates": len(candidates),
    }
    return sorted(images), excluded, images, counts


def read_ids(path: Path) -> list[str]:
    return path.read_text().split()


def write_ids(path: Path, ids: list[str]) -> None:
    path.write_text("".join(f"{i}\n" for i in ids))


def draw(pool: list[str], seed: int) -> list[str]:
    """SAMPLE_SIZE dishes without replacement, sorted; the pool's order does not matter."""
    if len(pool) < config.SAMPLE_SIZE:
        raise ValueError(f"expected at least {config.SAMPLE_SIZE} pool dishes, got {len(pool)}")
    return sorted(random.Random(seed).sample(sorted(pool), config.SAMPLE_SIZE))


def draw_sample(pool: list[str]) -> list[str]:
    return draw(pool, config.SAMPLE_SEED)


def draw_large_sample(pool: list[str]) -> list[str]:
    """L300 of amendment 6."""
    return draw(pool, config.LARGE_SAMPLE_SEED)


def cmd_build_pool() -> int:
    def get(rel: str) -> bytes:
        return data.fetch_cached(rel, Path(rel).name)

    pool, excluded = build_pool(get, lambda rel: data.http_head(config.BASE_URL + rel))
    write_ids(config.POOL_FILE, pool)
    rows = "".join(f"{i}\t{reason}\n" for i, reason in sorted(excluded.items()))
    config.EXCLUDED_FILE.write_text("dish_id\treason\n" + rows)
    print(f"pool: {len(pool)} dishes, excluded: {len(excluded)}")
    for reason, n in sorted(Counter(excluded.values()).items()):
        print(f"  {reason}: {n}")
    return 0


def cmd_sample(check: bool) -> int:
    sample = draw_sample(read_ids(config.POOL_FILE))
    if not check:
        write_ids(config.SAMPLE_FILE, sample)
        print(f"wrote {len(sample)} ids to {config.SAMPLE_FILE.name}")
        return 0
    committed = read_ids(config.SAMPLE_FILE)
    if committed != sample:
        print(
            f"{config.SAMPLE_FILE.name} differs from the draw: "
            f"{len(set(committed) ^ set(sample))} ids differ, "
            f"{len(committed)} committed, {len(sample)} drawn"
        )
        return 1
    print(f"{config.SAMPLE_FILE.name} matches the draw ({len(sample)} ids)")
    return 0


def read_images(path: Path) -> dict[str, ImageCheck]:
    rows = [line.split("\t") for line in path.read_text().splitlines()[1:]]
    return {dish_id: (digest, int(w), int(h)) for dish_id, digest, w, h in rows}


def cmd_build_large_pool() -> int:
    def get(rel: str) -> bytes:
        return data.fetch_cached(rel, Path(rel).name)

    pool, excluded, images, counts = build_large_pool(
        get, lambda rel: data.http_head(config.BASE_URL + rel), data.image_bytes
    )
    write_ids(config.LARGE_POOL_FILE, pool)
    rows = "".join(f"{i}\t{reason}\n" for i, reason in sorted(excluded.items()))
    config.LARGE_EXCLUDED_FILE.write_text("dish_id\treason\n" + rows)
    rows = "".join(f"{i}\t{d}\t{w}\t{h}\n" for i, (d, w, h) in sorted(images.items()))
    config.LARGE_IMAGES_FILE.write_text("dish_id\tsha256\twidth\theight\n" + rows)
    for step, n in counts.items():
        print(f"{step}: {n}")
    print(f"pool: {len(pool)} dishes, excluded: {len(excluded)}")
    for reason, n in sorted(Counter(excluded.values()).items()):
        print(f"  {reason}: {n}")
    sizes = Counter((w, h) for _, w, h in images.values())
    print("image sizes: " + ", ".join(f"{w} x {h}: {n}" for (w, h), n in sorted(sizes.items())))
    return 0


def cmd_sample_large(check: bool) -> int:
    sample = draw_large_sample(read_ids(config.LARGE_POOL_FILE))
    name = config.LARGE_SAMPLE_FILE.name
    if not check:
        write_ids(config.LARGE_SAMPLE_FILE, sample)
        print(f"wrote {len(sample)} ids to {name}")
        return 0
    committed = read_ids(config.LARGE_SAMPLE_FILE)
    if committed != sample:
        print(
            f"{name} differs from the draw: {len(set(committed) ^ set(sample))} ids differ, "
            f"{len(committed)} committed, {len(sample)} drawn"
        )
        return 1
    print(f"{name} matches the draw ({len(sample)} ids)")
    return 0
