"""
ui.py - Streamlit UI for Email Campaign Automation System
"""

import streamlit as st
import pandas as pd
import json
import os
from agents.orchestrator_agent import EmailOpsOrchestrator
from agents.personalization_agent import PersonalizationAgent
from agents.deliverability_agent import DeliverabilityAgent
from agents.sendgrid_analytics import SendGridAnalytics
from dotenv import load_dotenv

load_dotenv()

# Page configuration
st.set_page_config(
    page_title="Email Campaign Automation",
    page_icon="📧",
    layout="wide"
)

st.title("📧 Email Campaign Automation System")
st.markdown("Powered by AutoGen AI Agents")

# Sidebar configuration
with st.sidebar:
    st.header("⚙️ Configuration")
    
    # Check API keys
    openai_key = os.getenv("OPENAI_API_KEY")
    sendgrid_key = os.getenv("SENDGRID_API_KEY")
    
    if openai_key:
        st.success("✅ OpenAI API configured")
    else:
        st.error("❌ OpenAI API key missing")
    
    if sendgrid_key:
        st.success("✅ SendGrid configured")
    else:
        st.warning("⚠️ SendGrid not configured (simulation mode)")
    
    st.markdown("---")
    st.markdown("### About")
    st.markdown("""
    This system uses 6 AI agents:
    1. **Strategy** - Campaign planning
    2. **Segmentation** - Audience targeting
    3. **Personalization** - Content generation
    4. **A/B Testing** - Variant selection
    5. **Deliverability** - Compliance check
    6. **Reporting** - Performance summary
    """)

# =============================================================================
# STEP 1: Upload Campaign Brief CSV
# =============================================================================

st.header("1️⃣ Campaign Brief")

brief_file = st.file_uploader("Upload Campaign Brief CSV", type="csv", key="brief")

if brief_file is not None:
    brief_df = pd.read_csv(brief_file)

    # Normalize column names and map common aliases to expected schema
    brief_df.columns = [str(c).strip().lower().replace(' ', '_') for c in brief_df.columns]

    aliases = {
        'campaign_id': ['campaignid', 'campaign_code', 'campaign', 'id', 'cid'],
        'brief': ['campaign_brief', 'description', 'summary'],
        'campaign_name': ['name', 'campaign'],
        'campaign_type': ['type', 'campaigncategory', 'category'],
        'cta': ['call_to_action', 'calltoaction', 'action']
    }

    for target, alts in aliases.items():
        if target not in brief_df.columns:
            for alt in alts:
                if alt in brief_df.columns:
                    brief_df.rename(columns={alt: target}, inplace=True)
                    break

    # Validate required columns before using them
    required_cols = ['campaign_id', 'brief', 'campaign_name', 'campaign_type', 'cta']
    missing = [c for c in required_cols if c not in brief_df.columns]

    use_manual = False
    if missing:
        st.warning(
            "Required columns missing in Campaign Brief CSV: " + ", ".join(missing) +
            "\nFound columns: " + ", ".join(list(brief_df.columns))
        )
        st.info("You can either upload a proper Campaign Brief CSV or enter the campaign details manually below.")

        # Provide a downloadable template
        template_csv = (
            "campaign_id,campaign_name,campaign_type,brief,cta\n"
            "C001_TEST,Holiday Promo,Promotional,Offer 20% off for returning users,Shop Now\n"
        )
        st.download_button(
            label="Download Campaign Brief Template",
            data=template_csv,
            file_name="campaign_brief_template.csv",
            mime="text/csv",
            key="download_brief_template"
        )

        with st.form("manual_brief_form"):
            st.subheader("Manual Campaign Brief")
            import time
            default_id = f"C{time.strftime('%Y%m%d%H%M%S')}"
            man_campaign_id = st.text_input("Campaign ID", value=default_id)
            man_campaign_name = st.text_input("Campaign Name")
            man_campaign_type = st.selectbox("Campaign Type", ["Promotional", "Transactional", "Newsletter", "Re-engagement", "Onboarding", "Other"])
            man_campaign_brief = st.text_area("Brief", height=150, placeholder="Describe the campaign goals, audience, and key message")
            man_campaign_cta = st.text_input("CTA", value="Learn More")
            submitted = st.form_submit_button("Use Manual Campaign Brief")

        if submitted:
            # Set in session state and continue without stopping
            st.session_state['campaign_id'] = man_campaign_id
            st.session_state['campaign_name'] = man_campaign_name
            st.session_state['campaign_type'] = man_campaign_type
            st.session_state['campaign_brief'] = man_campaign_brief
            st.session_state['campaign_cta'] = man_campaign_cta
            use_manual = True
        else:
            st.stop()

    if not use_manual:
        st.write("**Campaign Briefs Available:**")
        st.dataframe(brief_df, width="stretch")
        
        # Select a campaign
        selected_campaign = st.selectbox(
            "Select Campaign ID",
            brief_df['campaign_id'].tolist()
        )
    
    if use_manual:
        selected_campaign = st.session_state['campaign_id']
        campaign_brief = st.session_state['campaign_brief']
        campaign_name = st.session_state['campaign_name']
        campaign_type = st.session_state['campaign_type']
        campaign_cta = st.session_state['campaign_cta']
    else:
        selected_row = brief_df[brief_df['campaign_id'] == selected_campaign].iloc[0]
        campaign_brief = selected_row['brief']
        campaign_name = selected_row['campaign_name']
        campaign_type = selected_row['campaign_type']
        campaign_cta = selected_row['cta']
    
    st.success(f"**Selected:** {campaign_name}")
    st.write(f"**Type:** {campaign_type}")
    st.write(f"**Brief:** {campaign_brief}")
    st.write(f"**CTA:** {campaign_cta}")
else:
    st.warning("⚠️ Please upload a campaign brief CSV file.")
    st.stop()
# =============================================================================
# STEP 2: Upload User Data CSV
# =============================================================================

st.header("2️⃣ User Data")

uploaded_file = st.file_uploader("Upload User Data CSV", type="csv", key="users")

if uploaded_file is not None:
    df = pd.read_csv(uploaded_file)
    
    st.write(f"**Total Users:** {len(df)}")
    st.dataframe(df.head(10), width="stretch")
    
    # Show segmentation preview if subscription_status exists
    if 'subscription_status' in df.columns:
        st.subheader("📊 User Segmentation Preview")
        
        col1, col2 = st.columns(2)
        
        with col1:
            active_count = len(df[df['subscription_status'] == 'Active'])
            st.metric("Active Users", active_count)
        
        with col2:
            inactive_count = len(df[df['subscription_status'] != 'Active'])
            st.metric("Inactive Users", inactive_count)
    
    user_data_available = True
else:
    st.warning("⚠️ No user data uploaded. Please upload a CSV file.")
    user_data_available = False

# =============================================================================
# STEP 3: Run Campaign Pipeline
# =============================================================================

st.header("3️⃣ Run Campaign")

if st.button("🚀 Run AutoGen Pipeline", type="primary", disabled=not user_data_available):
    
    # Save uploaded file temporarily
    if uploaded_file is not None:
        os.makedirs('data', exist_ok=True)
        df.to_csv('data/user_data.csv', index=False)
        
    
    # Configure LLM
    llm_config = {
        "model": "gpt-4o-mini",
        "api_key": os.getenv("OPENAI_API_KEY"),
        "temperature": 0.7,
    }
    
    # Run pipeline with progress indicator
    with st.spinner("🤖 Running AI agents pipeline..."):
        try:
            orchestrator = EmailOpsOrchestrator(llm_config=llm_config)
            report = orchestrator.run_pipeline(campaign_brief)
            
            st.success("✅ Pipeline completed successfully!")
            
        except Exception as e:
            st.error(f"❌ Pipeline failed: {str(e)}")
            st.stop()
    
    # Load latest results
    import glob
    output_files = glob.glob('outputs/campaign_report_*.json')
    
    if output_files:
        latest_file = max(output_files, key=os.path.getctime)
        
        with open(latest_file, 'r') as f:
            results = json.load(f)
        
        # Store in session state for later use
        st.session_state['results'] = results
        st.session_state['latest_file'] = latest_file
        st.session_state['campaign_id'] = selected_campaign

# =============================================================================
# STEP 4: Display Results
# =============================================================================

if 'results' in st.session_state:
    results = st.session_state['results']
    
    st.header("4️⃣ Pipeline Results")
    
    # Create tabs for different agents
    tabs = st.tabs([
        "🤖 Strategy Agent",
        "👥 Segmentation",
        "✉️ Personalization",
        "🔬 A/B Testing",
        "✅ Compliance",
        "📧 Email Sending",  
        "📊 Report",
        "📈 Analytics"
    ])
    
    # TAB 0: Agent Summary
    with tabs[0]:
        st.subheader("📊 Agent Pipeline Summary")

        # Overview metrics from all agents
        st.markdown("### 🎯 Campaign Overview")
        col1, col2, col3, col4 = st.columns(4)

        # Agent Summary Summary
        strategy = results.get('strategy', {})
        if isinstance(strategy, str):
            try:
                strategy = json.loads(strategy)
            except:
                pass

        with col1:
            st.metric("🎯 Campaign Type", strategy.get('campaign_type', 'N/A'))
            st.metric("📢 CTA", strategy.get('cta', 'N/A')[:20] + "..." if len(strategy.get('cta', '')) > 20 else strategy.get('cta', 'N/A'))

        # Segmentation Agent Summary
        audience = results.get('audience', [])
        audience_size = results.get('audience_size', len(audience))

        with col2:
            st.metric("👥 Target Audience", audience_size)
            active_users = len([u for u in audience if u.get('subscription_status') == 'Active']) if audience else 0
            st.metric("✅ Active Users", active_users)

        # Personalization Agent Summary
        email_versions = results.get('email_versions', {})
        if isinstance(email_versions, str):
            try:
                email_versions = json.loads(email_versions)
            except:
                pass

        with col3:
            st.metric("✉️ Email Versions", len(email_versions))
            st.metric("🎨 Personalization", "Applied" if email_versions else "Pending")

        # A/B Testing Agent Summary
        ab_result = results.get('ab_result', {})
        winner = ab_result.get('winner', 'N/A')

        with col4:
            st.metric("🏆 A/B Winner", f"Version {winner.upper()}" if winner != 'N/A' else 'N/A')
            confidence = ab_result.get('analysis', {}).get('confidence', 'N/A')
            st.metric("🎯 Confidence", confidence)

        # Agent Status Summary
        st.markdown("### 🤖 Agent Execution Status")

        agents_status = {
            "Strategy Agent": bool(strategy),
            "Segmentation Agent": bool(audience),
            "Personalization Agent": bool(email_versions),
            "A/B Testing Agent": bool(ab_result),
            "Compliance Agent": bool(results.get('compliance_report')),
            "Deliverability Agent": bool(results.get('delivery_report')),
            "Reporting Agent": bool(results.get('final_report'))
        }

        status_cols = st.columns(len(agents_status))
        for i, (agent_name, status) in enumerate(agents_status.items()):
            with status_cols[i]:
                if status:
                    st.success(f"✅ {agent_name}")
                else:
                    st.error(f"❌ {agent_name}")

        # Key Results Summary
        st.markdown("### 📈 Key Results")

        summary_cols = st.columns(3)

        with summary_cols[0]:
            st.markdown("**📧 Email Performance**")
            delivery_report = results.get('delivery_report', {})
            if delivery_report:
                st.write(f"• Sent: {delivery_report.get('total_sent', 0)}")
                st.write(f"• Delivered: {delivery_report.get('successful', 0)}")
                st.write(f"• Success Rate: {delivery_report.get('success_rate', 'N/A')}")
            else:
                st.write("• No emails sent yet")

        with summary_cols[1]:
            st.markdown("**📊 Campaign Metrics**")
            final_report = results.get('final_report', {})
            perf_summary = final_report.get('performance_summary', {})
            if perf_summary:
                st.write(f"• Winner: Version {perf_summary.get('ab_winner', 'N/A')}")
                st.write(f"• Confidence: {perf_summary.get('winner_confidence', 'N/A')}")
                st.write(f"• Improvement: {perf_summary.get('improvement_percentage', 0)}%")
            else:
                st.write("• Metrics pending")

        with summary_cols[2]:
            st.markdown("**✅ Compliance Status**")
            compliance = results.get('compliance_report', {})
            if compliance:
                compliant = compliance.get('compliant', False)
                spam_score = compliance.get('spam_score', 'N/A')
                rating = compliance.get('deliverability_rating', 'N/A')
                st.write(f"• Compliant: {'Yes' if compliant else 'No'}")
                st.write(f"• Spam Score: {spam_score}")
                st.write(f"• Rating: {rating}")
            else:
                st.write("• Compliance check pending")




        # Expandable detailed summary
        with st.expander("📊 Detailed Agent Outputs Summary"):
            st.markdown("#### 🤖 Strategy Agent Output")
            if strategy:
                st.write(f"- Campaign Type: {strategy.get('campaign_type', 'N/A')}")
                st.write(f"- CTA: {strategy.get('cta', 'N/A')}")
                st.write(f"- Metrics: {', '.join(strategy.get('metrics', []))}")
            else:
                st.write("No strategy data available")

            st.markdown("#### 👥 Segmentation Agent Output")
            if audience:
                st.write(f"- Total Audience: {len(audience)} users")
                st.write(f"- Active Users: {len([u for u in audience if u.get('subscription_status') == 'Active'])}")
            else:
                st.write("No audience data available")

            st.markdown("#### ✉️ Personalization Agent Output")
            if email_versions:
                st.write(f"- Generated {len(email_versions)} email versions")
                for version_key, version_data in email_versions.items():
                    if isinstance(version_data, dict):
                        subject = version_data.get('subject', 'No subject')
                    else:
                        subject = str(version_data)[:50] if version_data else 'No subject'
                    st.write(f"- {version_key.upper()}: {str(subject)[:50]}...")
            else:
                st.write("No email versions generated")

            st.markdown("#### 🏆 A/B Testing Agent Output")
            if ab_result:
                ab_winner = ab_result.get('winner', 'N/A')
                st.write(f"- Winner: Version {ab_winner}")
                st.write(f"- Confidence: {ab_result.get('analysis', {}).get('confidence', 'N/A')}")
                # Show fallback reason/method
                fallback = ab_result.get('fallback_reason') or ab_result.get('method', 'N/A')
                st.write(f"- Selected by: {fallback}")
                # Show mismatch warning if real metrics suggest a different winner
                if ab_result.get('winner_mismatch'):
                    real_w = ab_result.get('real_winner', 'N/A')
                    st.warning(f"⚠️ Real metrics suggest different winner: Version {real_w}. AB selected winner stays as Version {ab_winner}.")
            else:
                st.write("No A/B testing results available")

            st.markdown("#### ✅ Compliance Agent Output")
            compliance = results.get('compliance_report', {})
            if compliance:
                st.write(f"- Compliant: {compliance.get('compliant', False)}")
                st.write(f"- Spam Score: {compliance.get('spam_score', 'N/A')}")
            else:
                st.write("No compliance check performed")

            st.markdown("#### 📧 Deliverability Agent Output")
            if delivery_report:
                st.write(f"- Emails Sent: {delivery_report.get('total_sent', 0)}")
                st.write(f"- Successful: {delivery_report.get('successful', 0)}")
                st.write(f"- Success Rate: {delivery_report.get('success_rate', 'N/A')}")
            else:
                st.write("No emails sent yet")

            st.markdown("#### 📊 Reporting Agent Output")
            if final_report:
                st.write(f"- Report Generated: {final_report.get('generated_at', 'N/A')}")
                st.write(f"- Performance Summary: Available")
                st.write(f"- AI Insights: {'Available' if final_report.get('ai_insights') else 'Pending'}")
            else:
                st.write("No final report generated")

    # TAB 2: Segmentation Agent
    with tabs[1]:
        st.subheader("👥 Target Audience Segmentation")
        audience = results.get('audience', [])
        audience_size = results.get('audience_size', len(audience))

        # Main metrics
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("🎯 Target Audience Size", audience_size)
        with col2:
            if audience:
                # Calculate segmentation stats
                audience_df = pd.DataFrame(audience)
                active_users = len(audience_df[audience_df.get('subscription_status') == 'Active']) if 'subscription_status' in audience_df.columns else 0
                st.metric("✅ Active Users", active_users)
        with col3:
            if audience:
                inactive_users = len(audience_df[audience_df.get('subscription_status') != 'Active']) if 'subscription_status' in audience_df.columns else 0
                st.metric("⏸️ Inactive Users", inactive_users)

        # Segmentation criteria and insights
        if audience:
            st.markdown("### 📊 Segmentation Insights")

            audience_df = pd.DataFrame(audience)

            # Show demographic breakdown if available
            col1, col2 = st.columns(2)

            with col1:
                if 'subscription_status' in audience_df.columns:
                    status_counts = audience_df['subscription_status'].value_counts()
                    st.markdown("**📈 Subscription Status Distribution:**")
                    for status, count in status_counts.items():
                        percentage = (count / len(audience_df)) * 100
                        st.write(f"• {status}: {count} users ({percentage:.1f}%)")

    # TAB 3: Personalization Agent
    with tabs[2]:
        st.subheader("✉️ Email Personalization")
        email_versions = results.get('email_versions', {})
        if isinstance(email_versions, str):
            try:
                email_versions = json.loads(email_versions)
            except:
                email_versions = {}

        if email_versions:
            st.markdown("### 📧 Generated Email Versions")
            for version_key, version_data in email_versions.items():
                with st.expander(f"Version {version_key.upper()}"):
                    if isinstance(version_data, dict):
                        st.write(f"**Subject:** {version_data.get('subject', 'No subject')}")
                        body = version_data.get('body', '')
                        if body:
                            st.write("**Body:**")
                            st.code(body[:500] + "..." if len(body) > 500 else body, language='html')
                        approach = version_data.get('approach', 'N/A')
                        st.write(f"**Approach:** {approach}")
                    else:
                        st.write(str(version_data))
        else:
            st.write("No email versions generated")

    # TAB 4: A/B Testing Agent
    with tabs[3]:
        st.subheader("🔬 A/B Testing Results")
        ab_result = results.get('ab_result', {})
        if ab_result:
            winner = ab_result.get('winner', 'N/A')
            st.metric("🏆 Winner", f"Version {winner.upper()}" if winner != 'N/A' else 'N/A')
            confidence = ab_result.get('analysis', {}).get('confidence', 'N/A')
            st.metric("🎯 Confidence", confidence)

            st.markdown("### 📊 Test Details")
            analysis = ab_result.get('analysis', {})
            if analysis:
                st.write(f"- Improvement: {analysis.get('improvement_percentage', 0)}%")
                st.write(f"- Method: {ab_result.get('method', 'N/A')}")
                if ab_result.get('winner_mismatch'):
                    st.warning(f"⚠️ Real metrics suggest different winner: Version {ab_result.get('real_winner', 'N/A')}")
        else:
            st.write("No A/B testing results available")

    # TAB 5: Compliance Agent
    with tabs[4]:
        st.subheader("✅ Compliance Check")
        compliance = results.get('compliance_report', {})
        if compliance:
            compliant = compliance.get('compliant', False)
            st.metric("📋 Compliant", "Yes" if compliant else "No")
            st.metric("🚫 Spam Score", compliance.get('spam_score', 'N/A'))
            st.metric("📊 Rating", compliance.get('deliverability_rating', 'N/A'))

            st.markdown("### 📝 Details")
            if compliance.get('issues'):
                st.write("**Issues:**")
                for issue in compliance.get('issues', []):
                    st.write(f"- {issue}")
            if compliance.get('warnings'):
                st.write("**Warnings:**")
                for warning in compliance.get('warnings', []):
                    st.write(f"- {warning}")
            if compliance.get('recommendations'):
                st.write("**Recommendations:**")
                for rec in compliance.get('recommendations', []):
                    st.write(f"- {rec}")
        else:
            st.write("No compliance check performed")

    # TAB 6: Email Sending
    with tabs[5]:
        st.subheader("📧 Email Delivery")
        delivery_report = results.get('delivery_report', {})

        # Extract segmentation and selected campaign/strategy from results/session
        segmented_users = None
        selected_campaign_id = st.session_state.get('campaign_id')

        # Try to pull audience (segmented users) from results
        audience = results.get('audience')
        if isinstance(audience, list) and audience:
            segmented_users = pd.DataFrame(audience)

        # Determine chosen email version/strategy (from A/B or strategy)
        chosen_version = None
        ab_result = results.get('ab_result', {}) or {}
        if isinstance(ab_result, dict):
            chosen_version = ab_result.get('winner')
        if not chosen_version:
            strategy = results.get('strategy', {}) or {}
            if isinstance(strategy, dict):
                chosen_version = strategy.get('recommended_version')

        # Email versions content
        email_versions = results.get('email_versions', {}) or {}
        if isinstance(email_versions, str):
            try:
                email_versions = json.loads(email_versions)
            except Exception:
                email_versions = {}

        # UI summary
        st.markdown("### 🎯 Target for Sending")
        col_a, col_b, col_c = st.columns(3)
        with col_a:
            st.metric("Campaign ID", selected_campaign_id or "N/A")
        with col_b:
            st.metric("Chosen Version", f"{str(chosen_version).upper()}" if chosen_version else "N/A")
        with col_c:
            st.metric("Segmented Users", len(segmented_users) if segmented_users is not None else 0)

        # Preview recipients
        if segmented_users is not None and not segmented_users.empty:
            with st.expander("Preview first 10 recipients"):
                preview_cols = [c for c in ['user_id', 'email', 'subscription_status', 'segment'] if c in segmented_users.columns]
                st.dataframe(segmented_users[preview_cols].head(10) if preview_cols else segmented_users.head(10), use_container_width=True)

        # Safety controls
        dry_run = st.checkbox("Dry run (do not actually send)", value=True, help="Preview and log actions without sending emails")
        confirm = st.checkbox("I understand this will send live emails to the segmented users", value=False, disabled=dry_run)

        # Sending controls
        can_send = segmented_users is not None and not segmented_users.empty and (confirm or dry_run)
        send_col1, send_col2, send_col3 = st.columns([1,1,2])
        with send_col1:
            batch_size = st.number_input("Batch size", min_value=10, max_value=1000, value=100, step=10)
        with send_col2:
            throttle_ms = st.number_input("Delay per batch (ms)", min_value=0, max_value=10000, value=200, step=50)

        send_clicked = st.button("Send emails to segmented users", type="primary", disabled=not can_send)

        if send_clicked:
            # Defensive: ensure email content selected
            if not email_versions:
                st.error("No email versions available to send.")
            else:
                # Choose content by winner or default to first
                chosen_key = None
                if chosen_version and str(chosen_version).lower() in email_versions:
                    chosen_key = str(chosen_version).lower()
                elif isinstance(email_versions, dict) and email_versions:
                    chosen_key = list(email_versions.keys())[0]

                content = email_versions.get(chosen_key) if chosen_key else None
                if not content or not isinstance(content, dict):
                    st.error("Selected email content is missing or invalid.")
                else:
                    subject = content.get('subject') or f"Campaign {selected_campaign_id}"
                    body = content.get('body') or ""

                    # Progress UI
                    total = len(segmented_users)
                    progress = st.progress(0)
                    status = st.empty()

                    # Prepare logging
                    log_path = os.path.join(os.getcwd(), 'email_delivery_log.csv')
                    log_exists = os.path.exists(log_path)

                    sent = 0
                    success = 0
                    failed = 0
                    errors = []

                    # Import email sender lazily
                    try:
                        from services.email_sender import send_email
                    except Exception as e:
                        send_email = None
                        errors.append(f"Email sender unavailable: {e}")

                    # Iterate in batches
                    for start in range(0, total, int(batch_size)):
                        end = min(start + int(batch_size), total)
                        batch_df = segmented_users.iloc[start:end]

                        # Send each email
                        for _, row in batch_df.iterrows():
                            to_email = row.get('email') or row.get('Email') or row.get('user_email')
                            user_id = row.get('user_id') or row.get('id')
                            if not to_email:
                                failed += 1
                                errors.append(f"Missing email for user {user_id}")
                                continue

                            meta = {
                                'campaign_id': selected_campaign_id,
                                'chosen_version': chosen_key,
                                'user_id': user_id
                            }

                            if dry_run or send_email is None:
                                # Simulate success
                                sent += 1
                                success += 1
                                # Log simulation
                                try:
                                    import csv
                                    with open(log_path, 'a', newline='', encoding='utf-8') as f:
                                        writer = csv.writer(f)
                                        if not log_exists:
                                            writer.writerow(['timestamp','campaign_id','user_id','email','status','provider_message_id','error'])
                                            log_exists = True
                                        writer.writerow([pd.Timestamp.now().isoformat(), selected_campaign_id, user_id, to_email, 'SIMULATED', '', ''])
                                except Exception as e:
                                    errors.append(f"Logging error: {e}")
                            else:
                                try:
                                    # send_email(to_email, subject, body, campaign_id, metadata)
                                    resp = send_email(to_email=to_email, subject=subject, html_content=body, campaign_id=selected_campaign_id, metadata=meta)
                                    sent += 1
                                    success += 1
                                    provider_id = ''
                                    if isinstance(resp, dict):
                                        provider_id = resp.get('message_id') or resp.get('id') or ''
                                    # Log
                                    try:
                                        import csv
                                        with open(log_path, 'a', newline='', encoding='utf-8') as f:
                                            writer = csv.writer(f)
                                            if not log_exists:
                                                writer.writerow(['timestamp','campaign_id','user_id','email','status','provider_message_id','error'])
                                                log_exists = True
                                            writer.writerow([pd.Timestamp.now().isoformat(), selected_campaign_id, user_id, to_email, 'SENT', provider_id, ''])
                                    except Exception as e:
                                        errors.append(f"Logging error: {e}")
                                except Exception as e:
                                    sent += 1
                                    failed += 1
                                    errors.append(str(e))
                                    # Log failure
                                    try:
                                        import csv
                                        with open(log_path, 'a', newline='', encoding='utf-8') as f:
                                            writer = csv.writer(f)
                                            if not log_exists:
                                                writer.writerow(['timestamp','campaign_id','user_id','email','status','provider_message_id','error'])
                                                log_exists = True
                                            writer.writerow([pd.Timestamp.now().isoformat(), selected_campaign_id, user_id, to_email, 'FAILED', '', str(e)])
                                    except Exception as e2:
                                        errors.append(f"Logging error: {e2}")

                        # Update progress after batch
                        progress.progress(min(1.0, end/total))
                        status.info(f"Processed {end}/{total} emails | Success: {success} | Failed: {failed}")

                        # Throttle between batches
                        if int(throttle_ms) > 0:
                            import time
                            time.sleep(int(throttle_ms)/1000.0)

                    # Finalize report and store in session
                    final_report = {
                        'total_sent': sent,
                        'successful': success,
                        'failed': failed,
                        'success_rate': round((success / sent) * 100, 2) if sent else 0,
                        'errors': errors
                    }

                    results['delivery_report'] = final_report
                    st.session_state['results'] = results

                    if dry_run:
                        st.warning("Dry run completed. No emails were actually sent.")
                    else:
                        st.success("Emails sending completed.")

        # Existing delivery metrics display
        if delivery_report:
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("📤 Total Sent", delivery_report.get('total_sent', 0))
            with col2:
                st.metric("✅ Successful", delivery_report.get('successful', 0))
            with col3:
                st.metric("📊 Success Rate", f"{delivery_report.get('success_rate', 'N/A')}%")

            st.markdown("### 📋 Delivery Details")
            st.write(f"- Failed: {delivery_report.get('failed', 0)}")
            if delivery_report.get('errors'):
                st.write("**Errors:**")
                for error in delivery_report.get('errors', []):
                    st.write(f"- {error}")
        else:
            st.write("No emails sent yet")

    # TAB 7: Report
    with tabs[6]:
        st.subheader("📊 Campaign Report")
        final_report = results.get('final_report', {})
        if final_report:
            st.markdown("### 📈 Performance Summary")
            perf_summary = final_report.get('performance_summary', {})
            if perf_summary:
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("🏆 A/B Winner", f"Version {perf_summary.get('ab_winner', 'N/A')}")
                with col2:
                    st.metric("🎯 Confidence", perf_summary.get('winner_confidence', 'N/A'))
                with col3:
                    st.metric("📈 Improvement", f"{perf_summary.get('improvement_percentage', 0)}%")

            st.markdown("### 🤖 AI Insights")
            ai_insights = final_report.get('ai_insights', '')
            if ai_insights:
                st.write(ai_insights)
            else:
                st.write("No AI insights available")

            st.markdown("### 📄 Full Report")
            st.json(final_report)
        else:
            st.write("No final report generated")

    # TAB 8: Analytics
    with tabs[7]:
        st.subheader("📈 Analytics")

        # SendGrid Global Stats
        st.markdown("### 🌐 SendGrid Global Account Stats")
        from agents.sendgrid_analytics import SendGridAnalytics
        from datetime import datetime, timedelta

        analytics_client = SendGridAnalytics()
        end_date = datetime.now().date()
        start_date = end_date - timedelta(days=30)

        global_stats = analytics_client.get_email_stats(str(start_date), str(end_date))

        if global_stats:
            st.markdown("**Last 30 Days Performance:**")
            stats_df = pd.DataFrame(global_stats)
            st.dataframe(stats_df, use_container_width=True)

            # Derived metrics
            derived = analytics_client.calculate_derived_metrics(global_stats)
            if derived:
                st.markdown("### 📊 Derived Metrics")
                col1, col2, col3 = st.columns(3)
                totals = derived.get('totals', {})
                rates = derived.get('rates', {})

                with col1:
                    st.metric("📤 Total Requests", totals.get('requests', 0))
                    st.metric("✅ Delivered", totals.get('delivered', 0))
                    st.metric("👁️ Unique Opens", totals.get('unique_opens', 0))

                with col2:
                    st.metric("🖱️ Unique Clicks", totals.get('unique_clicks', 0))
                    st.metric("📉 Bounces", totals.get('bounces', 0))
                    st.metric("🚫 Spam Reports", totals.get('spam_reports', 0))

                with col3:
                    st.metric("🚫 Blocks", totals.get('blocks', 0))
                    st.metric("📈 Delivery Rate", f"{rates.get('delivery_rate', 0):.1f}%")
                    st.metric("👁️ Open Rate", f"{rates.get('open_rate', 0):.1f}%")

            # Insights
            insights = analytics_client.get_campaign_insights(global_stats)
            if insights:
                st.markdown("### 💡 Insights & Recommendations")
                for insight in insights.get('insights', []):
                    st.write(f"• {insight}")
                if insights.get('recommendations'):
                    st.markdown("**Recommendations:**")
                    for rec in insights.get('recommendations', []):
                        st.write(f"• {rec}")
        else:
            st.warning("Unable to fetch SendGrid global stats. Check API key and permissions.")

        # Campaign Analytics
        analytics = results.get('analytics', {})
        if analytics:
            st.markdown("### 🎯 Campaign Analytics")
            st.json(analytics)
        else:
            st.write("No campaign analytics available")


