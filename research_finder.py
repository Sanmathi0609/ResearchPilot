import json
import requests
import xml.etree.ElementTree as ET

ARXIV_API_URL = "https://export.arxiv.org/api/query"

NS = {
    "atom": "http://www.w3.org/2005/Atom"
}


def search_arxiv(topic, max_results=5):
    params = {
        "search_query": f"all:{topic}",
        "start": 0,
        "max_results": max_results,
        "sortBy": "relevance",
        "sortOrder": "descending"
    }

    try:
        response = requests.get(
            ARXIV_API_URL,
            params=params,
            timeout=30
        )

        response.raise_for_status()
        return response.text

    except requests.exceptions.Timeout:
        print("Error: arXiv request timed out.")
        return None

    except requests.exceptions.RequestException as e:
        print(f"Error connecting to arXiv: {e}")
        return None


def parse_papers(xml_data):
    root = ET.fromstring(xml_data)
    papers = []

    for entry in root.findall("atom:entry", NS):
        title = entry.find("atom:title", NS).text.strip()
        abstract = entry.find("atom:summary", NS).text.strip()
        published = entry.find("atom:published", NS).text.strip()
        paper_url = entry.find("atom:id", NS).text.strip()

        authors = []

        for author in entry.findall("atom:author", NS):
            name = author.find("atom:name", NS).text.strip()
            authors.append(name)

        paper_id = paper_url.rstrip("/").split("/")[-1]

        paper = {
            "title": title,
            "abstract": abstract,
            "authors": authors,
            "published": published[:10],
            "url": paper_url,
            "source": "arXiv", 
            "paper_id": paper_id
        }

        papers.append(paper)

    return papers


def remove_duplicates(papers):
    unique_papers = []
    seen_ids = set()

    for paper in papers:
        paper_id = paper["paper_id"]

        if paper_id not in seen_ids:
            seen_ids.add(paper_id)
            unique_papers.append(paper)

    return unique_papers


def find_research(topic, max_results=5):
    xml_data = search_arxiv(topic, max_results)

    if xml_data is None:
        return []

    papers = parse_papers(xml_data)
    papers = remove_duplicates(papers)

    return papers


if __name__ == "__main__":
    topic = input("Enter research topic: ")

    papers = find_research(topic, max_results=5)

    with open("research_results.json", "w", encoding="utf-8") as file:
        json.dump(papers, file, indent=4, ensure_ascii=False)

    print("Research data saved to research_results.json")
    print(f"\nFound {len(papers)} unique papers!\n")

    for i, paper in enumerate(papers, start=1):
        print("=" * 60)
        print(f"PAPER {i}")
        print("Title:", paper["title"])
        print("Authors:", ", ".join(paper["authors"]))
        print("Published:", paper["published"])
        print("URL:", paper["url"])
        print("Source:",paper["source"])
        print("Abstract:", paper["abstract"][:300], "...")