import typing as t
import os
import requests
from datetime import datetime, timezone

try:
  from langchain_core.prompts import PromptTemplate
  from langchain_core.output_parsers import StrOutputParser
  from langchain_openai import ChatOpenAI
except Exception:  # optional dependency guard
  PromptTemplate = None  # type: ignore
  StrOutputParser = None  # type: ignore
  ChatOpenAI = None  # type: ignore

from .providers import aggregate_context, Article


def _create_intelligent_fallback_analysis(symbol: str, date: str, articles: list[Article], price_context: dict) -> str:
  """
  Create intelligent analysis based on article titles and content without requiring LLM.
  """
  # Analyze article titles for key themes
  meaningful_articles = [a for a in articles if not a['title'].startswith(('⚠️', '💡', '📅', '❌', '[RECENT]'))]
  
  if not meaningful_articles:
    return f"Analysis for {symbol} on {date}: {price_context['analysis']}. No relevant news articles found for this date. Price movements may be due to general market conditions or company-specific factors not covered in available news sources."
  
  # Extract key themes from titles and content
  themes = []
  sentiment_score = 0
  
  # Keywords for different types of news
  positive_keywords = ['beat', 'beats', 'strong', 'growth', 'up', 'rise', 'gain', 'profit', 'revenue', 'earnings', 'partnership', 'deal', 'acquisition', 'upgrade', 'outperformed', 'positive']
  negative_keywords = ['miss', 'misses', 'weak', 'down', 'fall', 'drop', 'loss', 'concern', 'decline', 'cut', 'downgrade', 'lawsuit', 'investigation', 'regulatory']
  fund_keywords = ['fund', 'portfolio', 'holding', 'investment', 'institutional']
  
  for article in meaningful_articles[:5]:  # Focus on top 5 articles
    title = article['title'].lower()
    content = article.get('content', '').lower()
    text = f"{title} {content}"
    
    # Sentiment analysis
    pos_count = sum(1 for kw in positive_keywords if kw in text)
    neg_count = sum(1 for kw in negative_keywords if kw in text)
    sentiment_score += pos_count - neg_count
    
    # Theme identification
    if any(kw in text for kw in fund_keywords):
      themes.append("institutional investment activity")
    if 'earnings' in text or 'revenue' in text or 'profit' in text:
      themes.append("earnings-related news")
    if 'partnership' in text or 'deal' in text or 'acquisition' in text:
      themes.append("corporate partnerships/deals")
    if 'ai' in text or 'artificial intelligence' in text:
      themes.append("AI developments")
    if 'regulatory' in text or 'antitrust' in text or 'doj' in text:
      themes.append("regulatory developments")
  
  # Build analysis
  analysis_parts = []
  
  # Price context
  if price_context['analysis'] != "Insufficient price data for analysis":
    analysis_parts.append(f"Price Analysis: {price_context['analysis']}")
  
  # News sentiment
  if sentiment_score > 0:
    analysis_parts.append(f"News Sentiment: Generally positive coverage with {len(meaningful_articles)} relevant articles")
  elif sentiment_score < 0:
    analysis_parts.append(f"News Sentiment: Mixed to negative coverage with {len(meaningful_articles)} relevant articles")
  else:
    analysis_parts.append(f"News Sentiment: Neutral coverage with {len(meaningful_articles)} relevant articles")
  
  # Key themes
  if themes:
    unique_themes = list(set(themes))
    analysis_parts.append(f"Key Themes: {', '.join(unique_themes[:3])}")
  
  # Article highlights
  top_articles = [a['title'] for a in meaningful_articles[:2]]
  if top_articles:
    analysis_parts.append(f"Notable Headlines: '{top_articles[0][:80]}...'" + (f" and '{top_articles[1][:60]}...'" if len(top_articles) > 1 else ""))
  
  # Conclusion
  if sentiment_score > 1:
    conclusion = f"The news sentiment suggests potential positive catalysts for {symbol} on {date}."
  elif sentiment_score < -1:
    conclusion = f"The news indicates potential headwinds for {symbol} on {date}."
  else:
    conclusion = f"News coverage for {symbol} on {date} appears mixed with no clear directional bias."
  
  analysis_parts.append(conclusion)
  analysis_parts.append("Note: This analysis is based on headline and content analysis due to AI processing limitations.")
  
  return " | ".join(analysis_parts)


def format_context_bullets(articles: list[Article]) -> str:
  lines: list[str] = []
  for i, a in enumerate(articles[:4]):  # Focus on top 4 articles for better analysis
    src = f" [{a.get('source')}]" if a.get("source") else ""
    ts = f" — {a.get('published')}" if a.get("published") else ""
    
    # Skip system messages - focus on real articles
    if a['title'].startswith(('⚠️', '💡', '📅', '❌', '[RECENT]')):
      continue
      
    # Include article content if available
    content = a.get('content', '').strip()
    if content and len(content) > 50:  # Only include substantial content
      # Truncate content for prompt efficiency
      if len(content) > 300:
        content = content[:300] + "..."
      lines.append(f"Article {i+1}: {a['title']}{src}{ts}")
      lines.append(f"Content: {content}")
      lines.append("")
    else:
      lines.append(f"Article {i+1}: {a['title']}{src}{ts}")
      lines.append("Content: [No content extracted]")
      lines.append("")
      
  return "\n".join(lines) if lines else "No substantial article content available for analysis."


def _analyze_price_context(price_window: list[dict], target_ts: int) -> dict:
  """
  Analyze price movement in the week before and after the target timestamp.
  Returns detailed context about whether price was higher/lower.
  """
  if not price_window:
    return {"summary": "No price data available", "analysis": "Insufficient price data for analysis"}
  
  # Sort by timestamp
  sorted_prices = sorted(price_window, key=lambda x: x.get("time", 0))
  values = [p.get("value") for p in sorted_prices if isinstance(p.get("value"), (int, float))]
  times = [p.get("time") for p in sorted_prices if isinstance(p.get("time"), (int, float))]
  
  if not values or not times:
    return {"summary": "No valid price data", "analysis": "Insufficient price data for analysis"}
  
  # Find target point and split into before/after
  target_price = None
  week_before = []
  week_after = []
  
  for i, (t, v) in enumerate(zip(times, values)):
    days_diff = abs(t - target_ts) / (24 * 3600)  # Convert to days
    
    if abs(t - target_ts) < 12 * 3600:  # Within 12 hours of target
      target_price = v
    elif t < target_ts and days_diff <= 7:  # Week before
      week_before.append(v)
    elif t > target_ts and days_diff <= 7:  # Week after
      week_after.append(v)
  
  # Calculate analysis
  analysis_parts = []
  
  if target_price is not None:
    analysis_parts.append(f"Target price: ${target_price:.2f}")
    
    if week_before:
      avg_before = sum(week_before) / len(week_before)
      vs_before = ((target_price - avg_before) / avg_before) * 100
      if vs_before > 1:
        analysis_parts.append(f"UP {vs_before:.1f}% vs week before (${avg_before:.2f})")
      elif vs_before < -1:
        analysis_parts.append(f"DOWN {abs(vs_before):.1f}% vs week before (${avg_before:.2f})")
      else:
        analysis_parts.append(f"Flat vs week before (${avg_before:.2f})")
    
    if week_after:
      avg_after = sum(week_after) / len(week_after)
      vs_after = ((avg_after - target_price) / target_price) * 100
      if vs_after > 1:
        analysis_parts.append(f"Price rose {vs_after:.1f}% in week after (${avg_after:.2f})")
      elif vs_after < -1:
        analysis_parts.append(f"Price fell {abs(vs_after):.1f}% in week after (${avg_after:.2f})")
      else:
        analysis_parts.append(f"Price flat in week after (${avg_after:.2f})")
  
  return {
    "summary": f"Price range: ${min(values):.2f} - ${max(values):.2f}",
    "analysis": " | ".join(analysis_parts) if analysis_parts else "Limited price movement data"
  }


def _direct_chat_completion(prompt_text: str) -> t.Optional[str]:
  base_url = (os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL") or "http://host.docker.internal:1234/v1").rstrip("/")
  model = os.getenv("LLM_MODEL") or os.getenv("OPENAI_MODEL") or "qwen2.5:7b"
  api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or "dummy"
  
  print(f"DEBUG: Sending prompt to LLM:\n{prompt_text[:500]}...")  # Debug logging
  
  try:
    # Prefer native Ollama API when detected (port 11434) for faster responses
    if ":11434" in base_url:
      ollama_base = base_url.replace("/v1", "")
      r = requests.post(
        f"{ollama_base}/api/chat",
        json={
          "model": model,
          "messages": [
            {"role": "system", "content": "You are a financial analyst. Provide specific, detailed analysis based on the exact content provided. Never give generic responses."},
            {"role": "user", "content": prompt_text},
          ],
          "stream": False,
          "options": {
            "num_predict": 200,  # Shorter responses to reduce timeout
            "temperature": 0.2,  # Lower temperature for faster, more focused responses
            "top_p": 0.8,
            "repeat_penalty": 1.1,
          },
        },
        timeout=25,  # Reduced timeout
      )
      r.raise_for_status()
      data = r.json()
      msg = (data.get("message") or {}).get("content")
      if isinstance(msg, str) and msg.strip():
        print(f"DEBUG: LLM Response: {msg[:200]}...")  # Debug logging
        return msg.strip()
      return None

    # Fallback to OpenAI-compatible endpoint
    resp = requests.post(
      f"{base_url}/chat/completions",
      headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
      },
      json={
        "model": model,
        "messages": [
          {"role": "system", "content": "You are a financial analyst. Provide specific, detailed analysis based on the exact content provided. Never give generic responses."},
          {"role": "user", "content": prompt_text}
        ],
        "temperature": 0.3,
        "max_tokens": 500,
        "stream": False,
      },
      timeout=45,
    )
    resp.raise_for_status()
    data = resp.json()
    content = (data.get("choices") or [{}])[0].get("message", {}).get("content")
    if isinstance(content, str) and content.strip():
      print(f"DEBUG: LLM Response: {content[:200]}...")  # Debug logging
      return content.strip()
    return None
  except Exception as e:
    print(f"DEBUG: LLM Error: {e}")
    return None


def explain_move(symbol: str, ts_unix: int, direction: t.Literal["up", "down"] | None = None, price_window: t.Optional[list[dict]] = None) -> dict:
  print(f"DEBUG: Starting analysis for {symbol} at {ts_unix}")
  
  # Get articles
  articles = aggregate_context(symbol=symbol, ts_unix=ts_unix)
  print(f"DEBUG: Retrieved {len(articles)} articles")
  
  # Debug article content
  for i, a in enumerate(articles[:3]):
    content_length = len(a.get('content', ''))
    print(f"DEBUG: Article {i+1}: '{a['title'][:50]}...' Content length: {content_length}")
  
  sources = [{"title": a["title"], "url": a["url"], "source": a.get("source"), "published": a.get("published")} for a in articles]
  
  # Format articles for analysis
  context_bullets = format_context_bullets(articles)
  exact_date = datetime.fromtimestamp(ts_unix, tz=timezone.utc).strftime("%Y-%m-%d")
  
  # Price analysis
  price_context = _analyze_price_context(price_window or [], ts_unix)
  print(f"DEBUG: Price context: {price_context['analysis']}")
  
  # Check if we have real content to analyze
  has_real_content = any(
    a.get('content', '').strip() and len(a.get('content', '')) > 50 
    for a in articles 
    if not a['title'].startswith(('⚠️', '💡', '📅', '❌', '[RECENT]'))
  )

  # Also check if we have meaningful titles to analyze
  has_meaningful_titles = any(
    not a['title'].startswith(('⚠️', '💡', '📅', '❌', '[RECENT]')) and len(a['title']) > 20
    for a in articles
  )

  print(f"DEBUG: Has real content: {has_real_content}, Has meaningful titles: {has_meaningful_titles}")

  # If no content but have meaningful titles, proceed with title-based analysis
  if not has_real_content and not has_meaningful_titles:
    return {
      "symbol": symbol,
      "ts": ts_unix,
      "summary": f"Analysis for {symbol} on {exact_date}: {price_context['analysis']}. No detailed article content or meaningful headlines available - this may be due to historical date limitations or content extraction issues. The system found {len(articles)} articles but could not extract substantial content for analysis.",
      "sources": sources,
      "retrieved": articles,
    }

  # Create comprehensive prompt - handle both content and title-only scenarios
  if has_real_content:
    prompt = f"""FINANCIAL ANALYSIS TASK

You are analyzing {symbol} stock on {exact_date}.

PRICE MOVEMENT DATA:
{price_context['analysis']}

NEWS ARTICLES AND CONTENT:
{context_bullets}

ANALYSIS REQUIREMENTS:
1. Start with the price movement context (how much it moved vs. week before/after)
2. Analyze the specific article content provided above
3. Identify concrete catalysts from the articles (earnings, announcements, analyst ratings, etc.)
4. Explain WHY the price moved based on the news content
5. Provide a clear conclusion

Do NOT use generic phrases like "typical market movements" or "general market context".
Base your analysis ONLY on the specific content provided above.

Write 200-250 words with specific details from the articles."""
  else:
    # Title-based analysis when content is not available
    title_bullets = "\n".join([
      f"• {a['title']} [{a.get('source', 'Unknown')}] — {a.get('published', 'No date')}"
      for a in articles[:5] 
      if not a['title'].startswith(('⚠️', '💡', '📅', '❌', '[RECENT]'))
    ])
    
    prompt = f"""FINANCIAL ANALYSIS TASK

You are analyzing {symbol} stock on {exact_date}.

PRICE MOVEMENT DATA:
{price_context['analysis']}

NEWS HEADLINES (Content extraction failed, but analyze based on titles):
{title_bullets}

ANALYSIS REQUIREMENTS:
1. Start with the price movement context
2. Analyze the headlines to identify potential catalysts (earnings, partnerships, analyst coverage, regulatory news, etc.)
3. Infer the likely impact on stock price based on headline sentiment and themes
4. Explain potential reasons for price movement based on headline analysis
5. Note that this analysis is based on headlines only due to content extraction limitations

Focus on identifying specific themes, companies mentioned, financial metrics, or events referenced in the headlines.
Avoid generic statements and provide specific insights based on the headlines shown.

Write 150-200 words with specific analysis of the headlines provided."""

  # Get LLM analysis
  summary = _direct_chat_completion(prompt)
  
  if not summary or len(summary.strip()) < 50:
    # Create intelligent fallback analysis based on available data
    fallback_summary = _create_intelligent_fallback_analysis(symbol, exact_date, articles, price_context)
    
    return {
      "symbol": symbol,
      "ts": ts_unix,
      "summary": fallback_summary,
      "sources": sources,
      "retrieved": articles,
    }
  
  # Validate response quality
  if any(phrase in summary.lower() for phrase in [
    "typical market movements", 
    "general market context", 
    "shows normal", 
    "recent headlines provide",
    "shows typical"
  ]):
    # Force a retry with even more aggressive prompt
    retry_prompt = f"""The previous response was too generic. You must analyze the SPECIFIC content provided.

{symbol} on {exact_date}: {price_context['analysis']}

ARTICLE DETAILS:
{context_bullets}

Analyze the specific events, numbers, and details mentioned in these articles. Connect them directly to the price movement. NO generic financial language allowed."""
    
    retry_summary = _direct_chat_completion(retry_prompt)
    if retry_summary and len(retry_summary.strip()) > 50:
      summary = retry_summary

  return {
    "symbol": symbol,
    "ts": ts_unix,
    "summary": summary,
    "sources": sources,
    "retrieved": articles,
  } 