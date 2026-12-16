import argparse
from contextlib import closing

from helpers.config import get_settings

from .VectorDBProviderFactory import VectorDBProviderFactory


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("collections", nargs="+")
    args = parser.parse_args()
    settings = get_settings()
    provider = VectorDBProviderFactory(settings).create(settings.VECTOR_DB_BACKEND)
    provider.connect()
    with closing(provider.client):
        for collection in args.collections:
            provider.prepare_hybrid(collection)
            print(f"BM25 ready for {collection}")


if __name__ == "__main__":
    main()
