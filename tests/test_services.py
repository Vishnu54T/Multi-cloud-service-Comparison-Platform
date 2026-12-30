"""Tests for API response handling, pagination, currency conversion, and failure fallbacks."""

from unittest.mock import MagicMock, patch

import requests

from services.aws_service import fetch_aws_s3_prices
from services.azure_service import fetch_azure_vm_prices
from services.fx_service import convert_amount, fetch_usd_to_inr, format_currency
from services.gcp_service import fetch_gcp_storage_prices


def test_fx_fallback_on_network_error():
    with patch("services.fx_service.requests.get", side_effect=requests.ConnectionError("offline")):
        fx = fetch_usd_to_inr()
        assert fx.is_live is False
        assert fx.usd_to_inr > 0
        assert "Cached" in fx.source


def test_currency_formatting():
    assert format_currency(10.0, "USD", 93.0) == "$10.00"
    assert format_currency(10.0, "INR", 93.0) == "₹930.00"
    assert convert_amount(2.0, "INR", 90.0) == 180.0


def test_azure_pagination_and_spot_exclusion():
    page1 = MagicMock()
    page1.raise_for_status = MagicMock()
    page1.json.return_value = {
        "Items": [
            {
                "meterName": "B2s",
                "productName": "Virtual Machines BS Series",
                "unitOfMeasure": "1 Hour",
                "retailPrice": 0.0416,
                "currencyCode": "USD",
            },
            {
                "meterName": "B2s Spot",
                "productName": "Virtual Machines BS Series",
                "unitOfMeasure": "1 Hour",
                "retailPrice": 0.009,
                "currencyCode": "USD",
            },
        ],
        "NextPageLink": "https://prices.azure.com/api/retail/prices?page=2",
    }
    page2 = MagicMock()
    page2.raise_for_status = MagicMock()
    page2.json.return_value = {
        "Items": [
            {
                "meterName": "B2s",
                "productName": "Virtual Machines BS Series Windows",
                "unitOfMeasure": "1 Hour",
                "retailPrice": 0.0496,
                "currencyCode": "USD",
            }
        ],
        "NextPageLink": None,
    }

    with patch("services.azure_service.requests.get", side_effect=[page1, page2]):
        recs, msg = fetch_azure_vm_prices(regions=["US East"], skus=["Standard_B2s"])
        assert len(recs) == 2  # Spot meter excluded!
        assert {r["os_or_engine"] for r in recs} == {"Linux", "Windows"}
        assert "Fetched 2" in msg


def test_azure_api_failure_handled_gracefully():
    with patch("services.azure_service.requests.get", side_effect=requests.Timeout("timed out")):
        recs, msg = fetch_azure_vm_prices(regions=["US East"], skus=["Standard_B2s"])
        assert recs == []
        assert "failed" in msg.lower()


def test_aws_s3_api_failure_handled_gracefully():
    with patch("services.aws_service.requests.get", side_effect=requests.ConnectionError("unreachable")):
        recs, msg = fetch_aws_s3_prices(regions=["US East"])
        assert recs == []
        assert "Could not reach AWS" in msg


def test_gcp_missing_api_key_graceful():
    with patch("services.gcp_service.get_gcp_api_key", return_value=""):
        recs, msg = fetch_gcp_storage_prices()
        assert recs == []
        assert "GCP_API_KEY" in msg
