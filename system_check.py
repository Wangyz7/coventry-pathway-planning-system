from __future__ import annotations

from server import APP_VERSION, career_projection, normalize_profile, qa_answer, route_details, what_if_result
from server import generate_pathway_result


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> None:
    profile = normalize_profile(
        {
            "qualificationSystem": "A-level",
            "predictedGrades": "ABB",
            "englishStatus": "IELTS pending",
            "campusPreference": "Main campus",
            "studyMode": "Full-time",
            "targetSubject": "Computer Science",
        }
    )
    improved_profile = normalize_profile(
        {
            "qualificationSystem": "A-level",
            "predictedGrades": "ABB",
            "englishStatus": "IELTS 6.0 achieved",
            "campusPreference": "Main campus",
            "studyMode": "Full-time",
            "targetSubject": "Computer Science",
        }
    )
    higher_english_profile = normalize_profile(
        {
            "qualificationSystem": "A-level",
            "predictedGrades": "ABB",
            "englishStatus": "IELTS 6.5 achieved",
            "campusPreference": "Either",
            "studyMode": "Full-time",
            "targetSubject": "Computer Science",
        }
    )
    business_profile = normalize_profile(
        {
            "qualificationSystem": "A-level",
            "predictedGrades": "BCC",
            "englishStatus": "IELTS 6.0 achieved",
            "campusPreference": "City campus",
            "studyMode": "Full-time",
            "targetSubject": "Business Analytics",
        }
    )

    pathway = generate_pathway_result(profile)
    assert_true(bool(pathway["routes"]), "No routes were generated.")
    assert_true(bool(pathway["recommendedRouteId"]), "No recommended route was produced.")
    assert_true(bool(pathway["graph"]["nodes"]), "The graph payload is empty.")
    assert_true(
        any("primaryVisible" in node and "relevant" in node for node in pathway["graph"]["nodes"] if node["id"] not in {"profile", "screening"}),
        "Graph nodes are missing route visibility metadata.",
    )

    details = route_details(profile, pathway["recommendedRouteId"])
    assert_true("route" in details and details["route"]["id"] == pathway["recommendedRouteId"], "Route details failed.")

    comparison = what_if_result(profile, improved_profile)
    assert_true(bool(comparison["diffs"]), "Comparison returned no diffs.")

    careers = career_projection(profile)
    assert_true(bool(careers["subject"]), "Career projection returned no subject.")
    assert_true(bool(careers["roles"]), "Career projection returned no role list.")

    qa = qa_answer(profile, "Why am I not fully eligible yet for Computer Science?")
    assert_true(bool(qa["answerCn"]), "QA returned no Chinese answer.")
    assert_true("citations" in qa, "QA returned no citation field.")

    direct_entry = generate_pathway_result(improved_profile)
    assert_true(direct_entry["recommendedRouteId"] == "main-route", "Improved profile did not recommend the main route.")
    assert_true(
        next(route["status"] for route in direct_entry["routes"] if route["id"] == "main-route") == "eligible",
        "IELTS 6.0 profile should be eligible for Computer Science direct entry.",
    )

    higher_english = generate_pathway_result(higher_english_profile)
    assert_true(
        next(route["status"] for route in higher_english["routes"] if route["id"] == "main-route") == "eligible",
        "Higher IELTS score should satisfy lower IELTS thresholds.",
    )

    business = generate_pathway_result(business_profile)
    assert_true(business["recommendedRouteId"] == "cu-business-route", "Business city-campus profile recommended the wrong route.")

    print("SYSTEM CHECK PASSED")
    print(f"version: {APP_VERSION}")
    print(f"recommended: {pathway['recommendedRouteId']}")
    print(f"graph_nodes: {len(pathway['graph']['nodes'])}")
    print(f"comparison_diffs: {len(comparison['diffs'])}")
    print(f"career_roles: {len(careers['roles'])}")
    print(f"qa_provider: {qa['llmProvider']}")


if __name__ == "__main__":
    main()
