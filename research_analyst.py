
import os
import json
import time

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from dotenv import load_dotenv
from google import genai

from research_finder import find_research


# PDF Creation Function
def create_pdf(content, filename="ResearchPilot_Report.pdf"):

    pdf = canvas.Canvas(filename, pagesize=A4)
    width, height = A4

    text_object = pdf.beginText(50, height - 50)
    text_object.setFont("Helvetica", 10)
    text_object.setLeading(15)

    for line in content.split("\n"):

        if text_object.getY() < 50:
            pdf.drawText(text_object)
            pdf.showPage()

            text_object = pdf.beginText(50, height - 50)
            text_object.setFont("Helvetica", 10)
            text_object.setLeading(15)

        text_object.textLine(line[:110])

    pdf.drawText(text_object)
    pdf.save()

    print(f"\nPDF saved successfully: {filename}")


# Load API Key
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    print("API Key not found! Check your .env file.")

else:

    client = genai.Client(api_key=api_key)

    print("Welcome to ResearchPilot!")

    topic = input("Enter your Research Topic: ")

    try:

        print("\nSearching research papers from arXiv...")

        papers = find_research(topic, max_results=5)

        if not papers:
            print("No research papers found.")

        else:

            print(f"\nFound {len(papers)} research papers!")

            with open("research_results.json", "w",
                      encoding="utf-8") as file:

                json.dump(
                    papers,
                    file,
                    indent=4,
                    ensure_ascii=False
                )

            paper_context = ""

            for i, paper in enumerate(papers, start=1):

                paper_context += f"""
PAPER {i}
Title: {paper['title']}
Authors: {', '.join(paper['authors'])}
Published: {paper['published']}
Abstract: {paper['abstract']}
URL: {paper['url']}
"""

            print("\nGenerating research content using Gemini...")

            # Gemini API Request
            response = None

            for attempt in range(3):
                try:
                    response = client.models.generate_content(
                        model="gemini-3.8-flash",
                        contents=f"""
Act as a research analyst.

Research Topic: {topic}

Use the following arXiv research papers
as reference material:

{paper_context}

Generate the following sections:

1. Introduction
2. Objectives
3. Existing System
4. Proposed System
5. Advantages
6. Research Paper Summaries
7. Important Findings
8. Methodology Comparison
9. Research Gaps
10. Future Research Directions
11. Conclusion
12. References

For Research Paper Summaries:
Summarize each paper separately.

For Important Findings:
Extract important findings from the collected papers.

For Methodology Comparison:
Compare the methodology, strengths, and limitations
of each paper. If information is missing, mention
"Not specified in the paper."

For Research Gaps:
Identify unresolved problems and missing research areas
based on the collected papers. Do not invent research gaps.

For Future Research Directions:
Suggest future research based on the identified gaps.
Clearly label them as suggestions.

Use simple and clear English.
Do not invent research findings or references.
"""
                    )
                    break

                except Exception as e:
                    if "503" in str(e) and attempt < 2:
                        wait_time = 5 * (attempt + 1)
                        print(f"Gemini temporarily unavailable. "
                              f"Retrying in {wait_time} seconds...")
                        time.sleep(wait_time)
                    else:
                        raise

            if response is not None:

                print("\n----- RESEARCHPILOT OUTPUT -----")
                print(response.text)

                # Create PDF
                create_pdf(response.text)

    except Exception as e:
        print("\nError:", e)
